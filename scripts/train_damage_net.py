"""Train our own multi-output neural network for damage detection and defect type.

Replaces the scikit-learn Extra Trees forest with a network defined in app/ournet.py and trained
from random initialization. It uses the same features, labels and partition as
scripts/train_damage.py, so its held-out results are directly comparable with the forest.
Hyper-parameters are chosen by 5-fold cross-validation on the training images only.
"""
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch
from PIL import Image
from torch import nn

from app.baseline import CATEGORIES, Baseline
from app.damage import NET_VERSION, DamageNet, features
from app.ournet import TabularNet, save
from scripts.train_damage import DATA, NAMES, ROOT, partition, read_csv, template

OUT = ROOT / "models/damage_net"
CACHE = ROOT / "data/cache/damage_features.npz"
# Short training and strong weight decay keep the sigmoid outputs from saturating (an earlier
# 250-epoch version gave near-zero damage scores to an obviously burnt demo board).
CANDIDATES = [{"hidden": [128, 64], "decay": d, "dropout": .4, "epochs": e}
              for e in (30, 80) for d in (1e-2, 1e-1)] + [{"hidden": [64], "decay": 1e-1, "dropout": .3, "epochs": 60}]


def fit(x: np.ndarray, y: np.ndarray, config: dict, seed: int) -> TabularNet:
    torch.manual_seed(seed)
    network = TabularNet(x.shape[1], y.shape[1], config["hidden"], config["dropout"])
    network.mean.copy_(torch.from_numpy(x.mean(axis=0)))
    network.scale.copy_(torch.from_numpy(x.std(axis=0) + 1e-3))
    positives = y.mean(axis=0).clip(.02, .98)
    loss_function = nn.BCEWithLogitsLoss(pos_weight=torch.tensor(np.sqrt((1 - positives) / positives), dtype=torch.float32))
    optimizer = torch.optim.AdamW(network.parameters(), lr=3e-3, weight_decay=config["decay"])
    xt, yt = torch.from_numpy(x), torch.from_numpy(y).float()
    generator = torch.Generator().manual_seed(seed)
    for _ in range(config["epochs"]):
        network.train()
        order = torch.randperm(len(xt), generator=generator)
        for start in range(0, len(order), 64):
            index = order[start:start + 64]
            if len(index) < 2:
                continue
            loss = loss_function(network(xt[index] + .02 * torch.randn(len(index), x.shape[1]) * network.scale), yt[index])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
    return network.eval()


@torch.inference_mode()
def scores(network: TabularNet, x: np.ndarray) -> np.ndarray:
    return torch.sigmoid(network(torch.from_numpy(x))).numpy()


def main() -> None:
    rows = read_csv(ROOT / "data/metadata/visa/project_split.csv")
    train, test = partition(rows)
    annotations = {}
    for category in CATEGORIES:
        for row in read_csv(DATA / category / "image_anno.csv"):
            labels = {v.strip().lower() for v in row["label"].split(",")} - {"normal"}
            annotations[row["image"]] = {NAMES[v] for v in labels}
    labels = sorted(set().union(*(annotations[r["image"]] for r in train)))
    y = np.asarray([[bool(annotations[r["image"]])] + [label in annotations[r["image"]] for label in labels]
                    for r in train + test], dtype=np.float32)
    split = len(train)
    templates = np.stack([template(rows, c) for c in CATEGORIES])
    key = hashlib.sha256(templates.tobytes() + "".join(r["image"] for r in train + test).encode()).hexdigest()
    if CACHE.exists() and str(np.load(CACHE)["key"]) == key:
        x = np.load(CACHE)["x"]
    else:
        baseline = {c: Baseline(ROOT / "models/exp01", c) for c in CATEGORIES}

        def extract(row: dict) -> np.ndarray:
            with Image.open(DATA / row["image"]) as image:
                result = baseline[row["object"]].predict(image)
                ratio = result["anomaly_score"] / result["threshold"]
                return features(image, row["object"], ratio, templates[CATEGORIES.index(row["object"])])
        with ThreadPoolExecutor(max_workers=4) as pool:
            x = np.stack(list(pool.map(extract, train + test))).astype(np.float32)
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(CACHE, x=x, key=key)
    x_train, y_train = x[:split], y[:split]

    # Choose the configuration by cross-validated loss on training images only.
    folds = np.random.default_rng(0).permutation(split) % 5
    results = []
    for config in CANDIDATES:
        losses = []
        for fold in range(5):
            network = fit(x_train[folds != fold], y_train[folds != fold], config, seed=fold)
            p = scores(network, x_train[folds == fold]).clip(1e-6, 1 - 1e-6)
            t = y_train[folds == fold]
            losses.append(float(-(t * np.log(p) + (1 - t) * np.log(1 - p)).mean()))
        results.append(float(np.mean(losses)))
        print(config, "cross-validated loss", round(results[-1], 4), flush=True)
    config = CANDIDATES[int(np.argmin(results))]
    network = fit(x_train, y_train, config, seed=42)
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT / "templates.npz", templates=templates)
    save(network, OUT, {
        "version": NET_VERSION, "architecture": "TabularNet", "inputs": int(x.shape[1]), "outputs": int(y.shape[1]),
        "hidden": config["hidden"], "dropout": config["dropout"], "outputs_meaning": ["damage", *labels],
        "labels": labels, "templates_sha256": hashlib.sha256((OUT / "templates.npz").read_bytes()).hexdigest(),
        "requires": "exp01-rgb32-v1", "source": "Amazon Science VisA, CC BY 4.0",
        "training": f"Random initialization; {config['epochs']} epochs AdamW; configuration chosen by 5-fold CV on training images."})
    model = DamageNet(OUT)
    held = np.stack([model.scores(v) for v in x[split:]])
    actual = y[split:]
    flagged = held[:, 0] >= .5
    truth = actual[:, 0] > 0
    tp, fp = int((flagged & truth).sum()), int((flagged & ~truth).sum())
    fn, tn = int((~flagged & truth).sum()), int((~flagged & ~truth).sum())
    suggestions, matches = Counter(), Counter()
    for row, values, alert in zip(test, held[:, 1:], flagged):
        if alert and values.max() >= .35:
            label = labels[int(values.argmax())]
            suggestions[label] += 1
            matches[label] += label in annotations[row["image"]]
    forest = json.loads((ROOT / "reports/damage_assessment.json").read_text())
    report = {
        "version": NET_VERSION, "architecture": config, "cross_validated_loss": dict(zip(map(str, CANDIDATES), results)),
        "held_out_images": len(test), "tn_fp_fn_tp": [tn, fp, fn, tp],
        "accuracy": (tn + tp) / len(test), "recall": tp / (tp + fn), "false_positive_rate": fp / (tn + fp),
        "suggestions": dict(suggestions), "correct_suggestions": dict(matches),
        "typed_alerts": sum(suggestions.values()), "correct_typed_alerts": sum(matches.values()),
        "forest_for_comparison": {k: forest[k] for k in ("tn_fp_fn_tp", "accuracy", "recall", "false_positive_rate",
                                                         "suggestions", "correct_suggestions")},
        "protocol": "Same partition, features and metrics as scripts/train_damage.py (forest).",
    }
    print(json.dumps(report, indent=2))
    (ROOT / "reports/damage_net.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
