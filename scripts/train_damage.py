"""Train a supervised advisory classifier on the original VisA image annotations."""
import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import confusion_matrix

from app.baseline import CATEGORIES, Baseline
from app.damage import VERSION, DamageModel, features, pixels

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw/visa"
OUT = ROOT / "models/damage"
NAMES = {"missing": "missing_component", "melt": "melt", "bent": "bent", "scratch": "scratch",
         "damage": "other", "extra": "extra_component", "dirt": "contamination",
         "wrong place": "misplacement", "burnt": "burnt"}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def partition(rows):
    # The supervised experiment repurposes historical anomalies. Never use demo cases.
    train, test = [], []
    samples = {"pcb1": ("036", "072"), "pcb2": ("036", "072"),
               "pcb3": ("019", "091"), "pcb4": ("002", "078")}
    for category in CATEGORIES:
        boards = [r for r in rows if r["object"] == category]
        train.extend(r for r in boards if r["split"] == "validation")
        test.extend(r for r in boards if r["split"] == "final_test" and r["label"] == "normal")
        defects = [r for r in boards if r["split"] == "final_test" and r["label"] == "anomaly"]
        defects.sort(key=lambda r: (Path(r["image"]).stem not in samples[category],
                                    hashlib.sha256(r["image"].encode()).digest()))
        test.extend(defects[:25])
        train.extend(defects[25:])
    assert not {r["image"] for r in train} & {r["image"] for r in test}
    return train, test


def template(rows, category):
    images = []
    paths = sorted(r["image"] for r in rows if r["object"] == category and r["split"] == "train")
    for path in np.random.default_rng(42).choice(paths, 64, replace=False):
        with Image.open(DATA / path) as image:
            images.append(pixels(image))
    return np.stack([np.mean(images, axis=0), np.std(images, axis=0)]).round().astype(np.uint8)


def export(forest, templates, labels):
    nodes, roots, votes = [], [], []
    offset = 0
    for estimator in forest.estimators_:
        tree = estimator.tree_
        roots.append(offset)
        idx = np.arange(tree.node_count)
        left = np.where(tree.children_left < 0, idx, tree.children_left) + offset
        right = np.where(tree.children_right < 0, idx, tree.children_right) + offset
        nodes.append(np.column_stack((tree.feature.clip(min=0), tree.threshold, left, right)))
        votes.append(tree.value[:, :, 1] / tree.value.sum(axis=2))
        offset += tree.node_count
    OUT.mkdir(exist_ok=True)
    path = OUT / "forest.npz"
    np.savez_compressed(path, templates=templates, labels=labels, nodes=np.vstack(nodes),
                        votes=np.vstack(votes), roots=roots)
    metadata = {"version": VERSION, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "labels": labels, "source": "Amazon Science VisA, CC BY 4.0",
                "requires": "exp01-rgb32-v1"}
    (OUT / "model.json").write_text(json.dumps(metadata, indent=2) + "\n")


def main():
    rows = read_csv(ROOT / "data/metadata/visa/project_split.csv")
    train, test = partition(rows)
    annotations = {}
    for category in CATEGORIES:
        for row in read_csv(DATA / category / "image_anno.csv"):
            labels = {v.strip().lower() for v in row["label"].split(",")} - {"normal"}
            annotations[row["image"]] = {NAMES[v] for v in labels}
    labels = sorted(set().union(*(annotations[r["image"]] for r in train)))
    targets = []
    for row in train + test:
        types = annotations[row["image"]]
        assert bool(types) == (row["label"] == "anomaly")
        targets.append([bool(types)] + [label in types for label in labels])
    y = np.asarray(targets, dtype=int)
    split = len(train)
    print("Training counts:", dict(zip(["damage", *labels], y[:split].sum(axis=0))), flush=True)
    templates = np.stack([template(rows, c) for c in CATEGORIES])
    baseline = {c: Baseline(ROOT / "models/exp01", c) for c in CATEGORIES}

    def extract(row):
        category = row["object"]
        with Image.open(DATA / row["image"]) as image:
            result = baseline[category].predict(image)
            ratio = result["anomaly_score"] / result["threshold"]
            return features(image, category, ratio, templates[CATEGORIES.index(category)])

    with ThreadPoolExecutor(max_workers=4) as pool:
        x = np.stack(list(pool.map(extract, train + test)))
    forest = ExtraTreesClassifier(n_estimators=160, max_depth=18, random_state=42, n_jobs=4)
    forest.fit(x[:split], y[:split])
    export(forest, templates, labels)
    model = DamageModel(OUT)
    scores = np.stack([model.scores(v) for v in x[split:]])
    np.testing.assert_allclose(scores, np.column_stack([p[:, 1] for p in forest.predict_proba(x[split:])]))
    actual = y[split:]
    flagged = scores[:, 0] >= .5
    tn, fp, fn, tp = confusion_matrix(actual[:, 0], flagged).ravel().tolist()
    suggestions = Counter()
    matches = Counter()
    for row, values, alert in zip(test, scores[:, 1:], flagged):
        if alert and values.max() >= .35:
            label = labels[values.argmax()]
            suggestions[label] += 1
            if label in annotations[row["image"]]:
                matches[label] += 1
    report = {
        "version": VERSION, "training_normal": 360, "training_defects": int(y[:split, 0].sum()),
        "protocol": "Historical VisA data, known category. 25 anomalies per category (two shared examples then SHA256 of path) and all 400 final-test normals withheld from supervised fitting. Other historical anomalies plus validation normals used for fitting. Demo excluded. Not independent production validation.",
        "held_out_images": len(test), "tn_fp_fn_tp": [tn, fp, fn, tp],
        "accuracy": (tn + tp) / len(test), "recall": tp / (tp + fn), "false_positive_rate": fp / (tn + fp),
        "type_metric": "One suggestion per flagged image at most. Match if listed among annotated types. False alerts count as incorrect suggestions.",
        "suggestions": dict(suggestions), "correct_suggestions": dict(matches),
        "held_out_labels": dict(zip(labels, actual[:, 1:].sum(axis=0).tolist())),
        "training_labels": dict(zip(labels, y[:split, 1:].sum(axis=0).tolist())),
    }
    print(json.dumps(report, indent=2))
    (ROOT / "reports/damage_assessment.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
