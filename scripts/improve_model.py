"""EXP03: normal-only fitting, fixed development selection, one historical regression check."""
import argparse
import csv
import hashlib
import json
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from app.baseline import CATEGORIES, Baseline
from app.categorization import identify_and_score
from app.highres import HighResolutionExtractor, HighResolutionModel
from scripts.experiment import batches, digest, metrics, rows, save_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "models/exp03"
REPORT = ROOT / "reports"
PROTOCOL = REPORT / "exp03_protocol.json"


def protocol():
    if PROTOCOL.exists():
        return json.loads(PROTOCOL.read_text())
    selected = []
    for category in CATEGORIES:
        for label in ("normal", "anomaly"):
            group = [r for r in rows("final_test", category) if r["label"] == label]
            group.sort(key=lambda r: hashlib.sha256(("exp03-development-42/" + r["image"]).encode()).hexdigest())
            selected += [{**r, "role": "development" if i < 20 else "historical_regression"} for i, r in enumerate(group)]
    report = {"created_utc": datetime.now(UTC).isoformat(), "records": selected,
              "manifest_sha256": digest(ROOT / "data/metadata/visa/project_split.csv"),
              "development": 160, "historical_regression": len(selected) - 160,
              "selection": "normal calibration quantiles .90/.95/.975/.99; patch-only or max(patch,rgb); maximize development recall with overall and per-category normal false rejection <=10%; tie-break precision then higher quantile",
              "candidate": "448 input,56x56 grid,100/448 channels,seed42,covariance+0.01I,sigma0.5,max patch score; original training/calibration partitions only",
              "limitation": "All 799 images were used in an earlier evaluation. The 639-image remainder is a historical regression set, NOT a new independent holdout. Never tune against its results."}
    save_json(PROTOCOL, report)
    return report


def fit():
    protocol()
    if (OUT / "model.json").exists():
        raise ValueError("EXP03 exists; do not overwrite an experiment")
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "models/exp02/backbone.pt", OUT / "backbone.pt")
    torch.set_num_threads(6)
    extractor = HighResolutionExtractor(OUT / "backbone.pt")
    started = time.perf_counter()
    metadata = {"model_version": "exp03-padim-r18-448-v1", "complete": False,
                "method": "high_resolution_patch_distribution", "input_size": 448, "patch_grid": 56,
                "features": 100, "regularization": .01, "seed": 42, "smoothing_sigma": .5,
                "image_score": "maximum patch score", "fusion": "patch_only",
                "backbone_sha256": digest(OUT / "backbone.pt"), "categories": {},
                "source_sha256": {name: digest(ROOT / name) for name in ("app/highres.py", "scripts/improve_model.py")},
                "manifest_sha256": digest(ROOT / "data/metadata/visa/project_split.csv"),
                "protocol_sha256": digest(PROTOCOL), "created_utc": datetime.now(UTC).isoformat()}
    calibration = []
    for category in CATEGORIES:
        total = np.zeros((3136, 100), dtype=np.float64)
        product = np.zeros((3136, 100, 100), dtype=np.float64)
        count = 0
        for _, images in batches(rows("train", category), 6):
            features = extractor.extract(images).astype(np.float64)
            total += features.sum(axis=0)
            # Position-wise BLAS multiplication avoids the much slower generic contraction.
            grouped = features.transpose(1, 2, 0)
            product += grouped @ grouped.transpose(0, 2, 1)
            count += len(features)
        mean = total / count
        covariance = (product - count * mean[:, :, None] * mean[:, None, :]) / (count - 1)
        covariance += np.eye(100)[None] * .01
        precision = np.linalg.inv(covariance).astype(np.float32)
        np.savez_compressed(OUT / f"{category}.npz", mean=mean.astype(np.float32), precision=precision)
        del product, covariance, precision
        baseline = Baseline(ROOT / "models/exp01", category)
        metadata["categories"][category] = {"threshold": 1, "pixel_threshold": 1, "patch_scale": 1,
                                            "rgb_scale": baseline.metadata["categories"][category]["threshold"],
                                            "artifact_sha256": digest(OUT / f"{category}.npz"), "train_images": count}
        save_json(OUT / "model.json", metadata)
        model = HighResolutionModel(OUT, category, extractor, baseline)
        maps = []
        for group, images in batches(rows("validation", category), 6):
            scored = model.score_features(extractor.extract(images))
            for row, image, patch_score in zip(group, images, model.image_scores(scored)):
                calibration.append({"image": row["image"], "category": category, "patch": float(patch_score),
                                    "rgb": float(baseline.predict(image)["anomaly_score"])})
            maps.append(scored)
        category_scores = [r["patch"] for r in calibration if r["category"] == category]
        metadata["categories"][category].update({"patch_scale": float(np.quantile(category_scores, .95, method="higher")),
                                                 "pixel_threshold": float(np.quantile(np.concatenate(maps), .995, method="higher")),
                                                 "calibration_images": len(category_scores)})
        save_json(OUT / "model.json", metadata)
        print(category, "fitted/calibrated", round(time.perf_counter() - started, 1), "seconds", flush=True)
        del model
    metadata["complete"] = True
    metadata["fit_seconds"] = time.perf_counter() - started
    save_json(OUT / "model.json", metadata)
    save_json(REPORT / "exp03_calibration.json", calibration)


def get_models():
    torch.set_num_threads(4)
    extractor = HighResolutionExtractor(OUT / "backbone.pt")
    return {c: HighResolutionModel(OUT, c, extractor, Baseline(ROOT / "models/exp01", c)) for c in CATEGORIES}


def collect(selected, automatic=False):
    models = get_models()
    scores = []
    for i, row in enumerate(selected):
        model = models[row["object"]]
        with Image.open(ROOT / "data/raw/visa" / row["image"]) as image:
            image = image.convert("RGB")
            features = model.extractor.extract([image])
            maps = model.score_features(features)
            score = float(model.image_scores(maps)[0])
            rgb = float(model.baseline.predict(image)["anomaly_score"])
            record = {"image": row["image"], "category": row["object"], "actual": int(row["label"] == "anomaly"), "patch": score, "rgb": rgb}
            if automatic:
                identified = identify_and_score(image, {c: m.baseline for c, m in models.items()})
                found = identified["category"]
                auto_model = models[found]
                auto_patch = score if found == row["object"] else float(auto_model.image_scores(auto_model.score_features(features))[0])
                record.update(automatic_category=found, automatic_patch=auto_patch, automatic_rgb=float(identified["anomaly_score"]))
        scores.append(record)
        if (i + 1) % 40 == 0:
            print("Scored", i + 1, flush=True)
    return scores


def scores_for(records, metadata, fusion):
    result = []
    for row in records:
        c = metadata["categories"][row["category"]]
        patch, rgb = row["patch"] / c["patch_scale"], row["rgb"] / c["rgb_scale"]
        result.append(max(patch, rgb) if fusion == "maximum" else patch)
    return np.asarray(result)


def develop():
    if (REPORT / "exp03_selection.json").exists():
        raise ValueError("Selection already frozen")
    records = collect([r for r in protocol()["records"] if r["role"] == "development"])
    save_json(REPORT / "exp03_development_scores.json", records)
    metadata = json.loads((OUT / "model.json").read_text())
    calibration = json.loads((REPORT / "exp03_calibration.json").read_text())
    candidates = []
    for fusion in ("patch_only", "maximum"):
        for quantile in (.90, .95, .975, .99):
            values = scores_for(records, metadata, fusion)
            thresholds = {c: float(np.quantile(scores_for([r for r in calibration if r["category"] == c], metadata, fusion), quantile, method="higher")) for c in CATEGORIES}
            relative = [s / thresholds[r["category"]] for s, r in zip(values, records)]
            flags = np.asarray(relative) > 1
            result = metrics([r["actual"] for r in records], relative, flags)
            per_category = {c: metrics([r["actual"] for r in records if r["category"] == c],
                                      [s for s, r in zip(relative, records) if r["category"] == c],
                                      [f for f, r in zip(flags, records) if r["category"] == c]) for c in CATEGORIES}
            candidates.append({"fusion": fusion, "quantile": quantile, "thresholds": thresholds,
                               "metrics": result, "per_category": per_category})
    eligible = [c for c in candidates if c["metrics"]["false_rejection_rate"] <= .1 and all(x["false_rejection_rate"] <= .1 for x in c["per_category"].values())]
    if not eligible:
        save_json(REPORT / "exp03_candidates.json", candidates)
        raise ValueError("No candidate meets the declared false-rejection constraint")
    winner = max(eligible, key=lambda c: (c["metrics"]["recall"], c["metrics"]["precision"], c["quantile"]))
    metadata["fusion"] = winner["fusion"]
    metadata["normal_quantile"] = winner["quantile"]
    for category in CATEGORIES:
        metadata["categories"][category]["threshold"] = winner["thresholds"][category]
    save_json(OUT / "model.json", metadata)
    save_json(REPORT / "exp03_selection.json", {"created_utc": datetime.now(UTC).isoformat(), "winner": winner, "candidates": candidates,
              "model_sha256": digest(OUT / "model.json"), "source_sha256": digest(ROOT / "app/highres.py"),
              "evaluation_source_sha256": digest(ROOT / "scripts/improve_model.py"),
              "protocol_sha256": digest(PROTOCOL), "limitation": protocol()["limitation"]})
    print(json.dumps(winner, indent=2))


def evaluate():
    if (REPORT / "exp03_regression.json").exists():
        raise ValueError("Regression already evaluated; do not tune against it")
    selection_path = REPORT / "exp03_selection_v2.json"
    selection = json.loads((selection_path if selection_path.exists() else REPORT / "exp03_selection.json").read_text())
    assert digest(OUT / "model.json") == selection["model_sha256"]
    assert digest(ROOT / "app/highres.py") == selection["source_sha256"]
    assert digest(ROOT / "scripts/improve_model.py") == selection["evaluation_source_sha256"]
    selected = [r for r in protocol()["records"] if r["role"] == "historical_regression"]
    records = collect(selected, automatic=True)
    metadata = json.loads((OUT / "model.json").read_text())
    relative = [score / metadata["categories"][row["category"]]["threshold"] for score, row in zip(scores_for(records, metadata, metadata["fusion"]), records)]
    for row, score in zip(records, relative):
        row.update(relative_score=float(score), flagged=int(score > 1))
    result = metrics([r["actual"] for r in records], relative, np.asarray(relative) > 1)
    result["per_category"] = {c: metrics([r["actual"] for r in records if r["category"] == c], [r["relative_score"] for r in records if r["category"] == c], [r["flagged"] for r in records if r["category"] == c]) for c in CATEGORIES}
    previous = list(csv.DictReader((REPORT / "final_predictions.csv").open()))
    images = {r["image"] for r in records}
    comparison = {}
    for version in ("exp01", "exp02"):
        group = [r for r in previous if r["model"] == version and r["image"] in images]
        comparison[version] = metrics([int(r["actual"]) for r in group], [float(r["relative_score"]) for r in group], [int(r["flagged"]) for r in group])
    comparison["exp03"] = result
    automatic_records = [{**r, "category": r["automatic_category"], "patch": r["automatic_patch"], "rgb": r["automatic_rgb"]} for r in records]
    automatic_relative = [score / metadata["categories"][row["category"]]["threshold"] for score, row in zip(scores_for(automatic_records, metadata, metadata["fusion"]), automatic_records)]
    automatic_result = metrics([r["actual"] for r in records], automatic_relative, np.asarray(automatic_relative) > 1)
    automatic_result["category_accuracy"] = float(np.mean([r["automatic_category"] == r["category"] for r in records]))
    for item in comparison.values():
        tn, fp, fn, tp = item["confusion_matrix_tn_fp_fn_tp"]
        item["accuracy"] = (tn + tp) / (tn + fp + fn + tp)
    tn, fp, fn, tp = automatic_result["confusion_matrix_tn_fp_fn_tp"]
    automatic_result["accuracy"] = (tn + tp) / (tn + fp + fn + tp)
    save_json(REPORT / "exp03_regression.json", {"created_utc": datetime.now(UTC).isoformat(), "results": comparison,
              "protocol": "639 historical images excluded from EXP03 selection; true category supplied for model comparison; separate automatic-category end-to-end measure; once-only regression comparison",
              "automatic_end_to_end": automatic_result, "limitation": protocol()["limitation"]})
    save_json(REPORT / "exp03_regression_predictions.json", records)
    print(json.dumps(comparison, indent=2))


def calibrate():
    """Revise selection using development data only, retaining the unsuccessful initial selection."""
    if (REPORT / "exp03_regression.json").exists() or (REPORT / "exp03_selection_v2.json").exists():
        raise ValueError("Revised selection is already fixed or regression has been opened")
    revision = {"created_utc": datetime.now(UTC).isoformat(), "base_protocol_sha256": digest(PROTOCOL),
                "reason": "Initial normal-validation-only calibration underperformed on development (32.5% recall). Reject it before regression evaluation.",
                "selection": "Use only the 160 development records. Calibrate category thresholds on its 20 normals/category at quantiles .85/.90/.95 (higher); compare patch_only versus maximum fusion. Maximize recall with per-category and overall false rejection <=10%; tie-break lower false rejection, precision, higher quantile.",
                "limitation": "Development sample is small and reused for selection. The 639 historical regression cases remain excluded until this selection is fixed; they are still not independently new data."}
    save_json(REPORT / "exp03_protocol_v2.json", revision)
    records = json.loads((REPORT / "exp03_development_scores.json").read_text())
    metadata = json.loads((OUT / "model.json").read_text())
    candidates = []
    for fusion in ("patch_only", "maximum"):
        values = scores_for(records, metadata, fusion)
        for quantile in (.85, .90, .95):
            thresholds = {c: float(np.quantile([v for v, r in zip(values, records) if r["category"] == c and r["actual"] == 0], quantile, method="higher")) for c in CATEGORIES}
            relative = np.asarray([v / thresholds[r["category"]] for v, r in zip(values, records)])
            result = metrics([r["actual"] for r in records], relative, relative > 1)
            per_category = {c: metrics([r["actual"] for r in records if r["category"] == c],
                                      [s for s, r in zip(relative, records) if r["category"] == c],
                                      [s > 1 for s, r in zip(relative, records) if r["category"] == c]) for c in CATEGORIES}
            candidates.append({"fusion": fusion, "quantile": quantile, "thresholds": thresholds, "metrics": result, "per_category": per_category})
    eligible = [c for c in candidates if c["metrics"]["false_rejection_rate"] <= .1 and all(x["false_rejection_rate"] <= .1 for x in c["per_category"].values())]
    winner = max(eligible, key=lambda c: (c["metrics"]["recall"], -c["metrics"]["false_rejection_rate"], c["metrics"]["precision"], c["quantile"]))
    metadata.update(fusion=winner["fusion"], normal_quantile=winner["quantile"],
                    threshold_rule="Per-category higher quantile of development normals; selected using only 160 development cases", threshold_calibration_images_per_category=20)
    for category in CATEGORIES:
        metadata["categories"][category]["threshold"] = winner["thresholds"][category]
    save_json(OUT / "model.json", metadata)
    save_json(REPORT / "exp03_selection_v2.json", {"created_utc": datetime.now(UTC).isoformat(), "winner": winner, "candidates": candidates,
              "model_sha256": digest(OUT / "model.json"), "source_sha256": digest(ROOT / "app/highres.py"),
              "evaluation_source_sha256": digest(ROOT / "scripts/improve_model.py"),
              "protocol_sha256": digest(REPORT / "exp03_protocol_v2.json"), "limitation": protocol()["limitation"]})
    print(json.dumps(winner, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fit", "develop", "calibrate", "evaluate"))
    args = parser.parse_args()
    {"fit": fit, "develop": develop, "calibrate": calibrate, "evaluate": evaluate}[args.action]()
