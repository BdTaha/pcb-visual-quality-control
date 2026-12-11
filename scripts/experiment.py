"""Reproducible EXP-02 fitting, validation, freezing and final evaluation."""
import argparse
import csv
import hashlib
import json
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
from torchvision.models import ResNet18_Weights

from app.baseline import CATEGORIES, Baseline
from app.patchmodel import FeatureExtractor, PatchModel

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw/visa"
MANIFEST = ROOT / "data/metadata/visa/project_split.csv"
OUTPUT = ROOT / "models/exp02"
REPORTS = ROOT / "reports"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rows(split, category=None):
    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        selected = [row for row in csv.DictReader(stream) if row["split"] == split and (not category or row["object"] == category)]
    if split in {"train", "validation"} and any(row["label"] != "normal" or row["official_split"] != "train" for row in selected):
        raise ValueError("Unexpected training/calibration data")
    return sorted(selected, key=lambda row: row["image"])


def batches(selected, batch_size=12):
    for start in range(0, len(selected), batch_size):
        group = selected[start:start + batch_size]
        images = []
        for row in group:
            with Image.open(DATA / row["image"]) as image:
                images.append(image.convert("RGB"))
        yield group, images


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def fit():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if (OUTPUT / "model.json").exists():
        raise ValueError("EXP-02 already fitted; preserve it rather than overwriting.")
    torch.manual_seed(42)
    torch.set_num_threads(6)
    torch.hub.set_dir(str(ROOT / "models/cache"))
    started = time.perf_counter()
    weights = ResNet18_Weights.IMAGENET1K_V1.get_state_dict(progress=True, check_hash=True)
    torch.save(weights, OUTPUT / "backbone.pt")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    extractor = FeatureExtractor(OUTPUT / "backbone.pt", device)
    metadata = {"model_version": "exp02-padim-r18-v1", "method": "padim_resnet18_64",
                "created_utc": datetime.now(UTC).isoformat(), "device": device,
                "seed": 42, "input_size": 224, "patch_grid": 28, "features": 64,
                "regularization": .05, "image_score": "mean of top 8 smoothed patch scores",
                "threshold_rule": "95th percentile normal calibration, higher; strict exceedance",
                "pixel_threshold_rule": "99.5th percentile normal calibration patch scores, higher",
                "manifest_sha256": digest(MANIFEST), "backbone_sha256": digest(OUTPUT / "backbone.pt"),
                "backbone_source": "https://download.pytorch.org/models/resnet18-f37072fd.pth",
                "source_sha256": {p: digest(ROOT / p) for p in ("app/patchmodel.py", "scripts/experiment.py")},
                "torch": torch.__version__, "python": sys.version, "platform": platform.platform(),
                "categories": {}, "final_test_evaluated": False}
    for category in CATEGORIES:
        count = 0
        total = np.zeros((784, 64), dtype=np.float64)
        product = np.zeros((784, 64, 64), dtype=np.float64)
        for _, images in batches(rows("train", category)):
            features = extractor.extract(images).astype(np.float64)
            count += len(features)
            total += features.sum(axis=0)
            product += np.einsum("bpc,bpd->pcd", features, features, optimize=True)
        mean = total / count
        covariance = (product - count * np.einsum("pc,pd->pcd", mean, mean)) / (count - 1)
        covariance += np.eye(64)[None] * .05
        precision = np.linalg.inv(covariance).astype(np.float32)
        np.savez_compressed(OUTPUT / f"{category}.npz", mean=mean.astype(np.float32), precision=precision)
        metadata["categories"][category] = {"train_images": count, "threshold": 1, "pixel_threshold": 1}
        save_json(OUTPUT / "model.json", metadata)
        model = PatchModel(OUTPUT, category, extractor)
        maps = np.concatenate([model.score_features(extractor.extract(images)) for _, images in batches(rows("validation", category))])
        scores = model.image_scores(maps)
        metadata["categories"][category].update({
            "threshold": float(np.quantile(scores, .95, method="higher")),
            "pixel_threshold": float(np.quantile(maps, .995, method="higher")),
            "validation_images": len(scores), "artifact_sha256": digest(OUTPUT / f"{category}.npz")})
        print(category, metadata["categories"][category], flush=True)
    metadata["duration_seconds"] = time.perf_counter() - started
    metadata["complete"] = True
    save_json(OUTPUT / "model.json", metadata)


def models():
    torch.set_num_threads(4)
    extractor = FeatureExtractor(OUTPUT / "backbone.pt", "cuda" if torch.cuda.is_available() else "cpu")
    return ({c: Baseline(ROOT / "models/exp01", c) for c in CATEGORIES},
            {c: PatchModel(OUTPUT, c, extractor) for c in CATEGORIES})


def metrics(labels, scores, flags):
    return {"images": len(labels), "auroc": float(roc_auc_score(labels, scores)),
            "average_precision": float(average_precision_score(labels, scores)),
            "recall": float(recall_score(labels, flags, zero_division=0)),
            "precision": float(precision_score(labels, flags, zero_division=0)),
            "f1": float(f1_score(labels, flags, zero_division=0)),
            "false_rejection_rate": float(np.mean(np.asarray(flags)[np.asarray(labels) == 0])),
            "confusion_matrix_tn_fp_fn_tp": confusion_matrix(labels, flags, labels=[0, 1]).ravel().tolist()}


def validate():
    baseline, patch = models()
    collected = {name: {"labels": [], "scores": [], "flags": []} for name in ("exp01", "exp02")}
    for index, row in enumerate(rows("validation")):
        with Image.open(DATA / row["image"]) as original:
            normal = original.convert("RGB")
        synthetic = normal.copy()
        rng = np.random.default_rng(42 + index)
        x, y = rng.integers(64, 144, size=2)
        sx, sy = normal.width / 224, normal.height / 224
        draw = ImageDraw.Draw(synthetic)
        if index % 2:
            draw.line((int(x * sx), int(y * sy), int((x + 35) * sx), int((y + 25) * sy)), fill="white", width=max(1, round(4 * sx)))
        else:
            draw.rectangle((int(x * sx), int(y * sy), int((x + 16) * sx), int((y + 16) * sy)), fill=(240, 20, 180))
        for label, image in [(0, normal), (1, synthetic)]:
            for name, model in [("exp01", baseline[row["object"]]), ("exp02", patch[row["object"]])]:
                prediction = model.predict(image)
                collected[name]["labels"].append(label)
                collected[name]["scores"].append(prediction["anomaly_score"] / prediction["threshold"])
                collected[name]["flags"].append(prediction["anomaly_detected"])
        if (index + 1) % 90 == 0:
            print("Synthetic validation", index + 1, flush=True)
    report = {"split": "360 normal validation images and 360 reproducible synthetic variants",
              "seed": 42, "limitation": "Synthetic proxy only; not evidence of real defect recall.",
              "results": {name: metrics(**values) for name, values in collected.items()}}
    save_json(REPORTS / "validation_comparison.json", report)
    print(json.dumps(report, indent=2))


def freeze():
    comparison = json.loads((REPORTS / "validation_comparison.json").read_text())
    selected = "exp02"
    report = {"created_utc": datetime.now(UTC).isoformat(), "selected": selected,
              "rationale": "EXP-02 supplies a spatial anomaly map and pretrained features; see synthetic validation tradeoff. Selection fixed before opening final test.",
              "validation": comparison["results"], "manifest_sha256": digest(MANIFEST),
              "artifacts": {str(p.relative_to(ROOT)): digest(p) for folder in (ROOT / "models/exp01", OUTPUT)
                            for p in folder.iterdir() if p.suffix in {".npz", ".pt"} or p.name == "model.json"},
              "source": {name: digest(ROOT / name) for name in ("app/baseline.py", "app/patchmodel.py", "app/categorization.py")}}
    if (REPORTS / "freeze.json").exists():
        raise ValueError("Model selection is already frozen.")
    save_json(REPORTS / "freeze.json", report)
    print("Model and thresholds frozen. Final evaluation may now run.")


def final_evaluation():
    frozen = json.loads((REPORTS / "freeze.json").read_text())
    if digest(MANIFEST) != frozen["manifest_sha256"]:
        raise ValueError("Split changed after freeze")
    for name, fingerprint in {**frozen["artifacts"], **frozen["source"]}.items():
        if digest(ROOT / name) != fingerprint:
            raise ValueError(f"Frozen artifact changed: {name}")
    if (REPORTS / "final_evaluation.json").exists():
        raise ValueError("Final evaluation exists; do not repeatedly tune against it.")
    baseline, patch = models()
    records = []
    pixel_labels, pixel_scores = [], []
    started = time.perf_counter()
    for index, row in enumerate(rows("final_test")):
        with Image.open(DATA / row["image"]) as stream:
            image = stream.convert("RGB")
        first = baseline[row["object"]].predict(image)
        second = patch[row["object"]].predict(image)
        actual = int(row["label"] == "anomaly")
        for name, prediction in [("exp01", first), ("exp02", second)]:
            records.append({"image": row["image"], "category": row["object"], "model": name,
                            "actual": actual, "score": prediction["anomaly_score"], "threshold": prediction["threshold"],
                            "relative_score": prediction["anomaly_score"] / prediction["threshold"],
                            "flagged": int(prediction["anomaly_detected"])})
        if row["mask"]:
            with Image.open(DATA / row["mask"]) as mask:
                truth = np.asarray(mask.resize((224, 224), Image.Resampling.NEAREST)) > 0
        else:
            truth = np.zeros((224, 224), dtype=bool)
        score_map = np.asarray(Image.fromarray(second["map"]).resize((224, 224), Image.Resampling.BILINEAR))
        # Fixed 224-grid localization evaluation; do not label this full-resolution pixel AUROC.
        pixel_labels.append(truth.ravel())
        pixel_scores.append((score_map / second["pixel_threshold"]).ravel())
        if (index + 1) % 100 == 0:
            print("Final evaluation", index + 1, flush=True)
    with (REPORTS / "final_predictions.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0])); writer.writeheader(); writer.writerows(records)
    results = {}
    for name in ("exp01", "exp02"):
        selected = [r for r in records if r["model"] == name]
        results[name] = metrics([r["actual"] for r in selected], [r["relative_score"] for r in selected], [r["flagged"] for r in selected])
        results[name]["per_category"] = {}
        for category in CATEGORIES:
            group = [r for r in selected if r["category"] == category]
            results[name]["per_category"][category] = metrics([r["actual"] for r in group], [r["relative_score"] for r in group], [r["flagged"] for r in group])
    report = {"created_utc": datetime.now(UTC).isoformat(), "protocol": "799 final project test images; true category supplied for defect evaluation; three demo images excluded",
              "model_selection": frozen["selected"], "results": results,
              "localization": {"grid": [224, 224], "pixel_auroc": float(roc_auc_score(np.concatenate(pixel_labels), np.concatenate(pixel_scores)))},
              "duration_seconds": time.perf_counter() - started,
              "errors": [r for r in records if r["model"] == "exp02" and r["actual"] != r["flagged"]],
              "limitation": "No changes to model or thresholds permitted based on these results; proposed success targets may not be met."}
    save_json(REPORTS / "final_evaluation.json", report)
    print(json.dumps({key: value for key, value in report.items() if key != "errors"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fit", "validate", "freeze", "final"))
    args = parser.parse_args()
    {"fit": fit, "validate": validate, "freeze": freeze, "final": final_evaluation}[args.action]()
