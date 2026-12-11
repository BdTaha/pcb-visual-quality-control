"""Train/calibrate EXP-01 or score an explicitly supplied image. Never reads test images in training."""
import argparse
import csv
import hashlib
import io
import json
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import PIL
from PIL import Image

from app.baseline import CATEGORIES, Baseline, nearest_scores, preprocess

ROOT = Path(__file__).resolve().parents[1]


def fingerprint(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def train(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    with args.manifest.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if len({row["image"] for row in rows}) != len(rows):
        raise ValueError("Manifest contains duplicate image paths.")
    selected = [row for row in rows if row["split"] in {"train", "validation"}]
    if not selected or any(row["label"] != "normal" or row["official_split"] != "train"
                           or row["object"] not in CATEGORIES for row in selected):
        raise ValueError("Training and calibration must use normal images from the official train split.")
    if args.output.exists() and any(args.output.iterdir()):
        raise ValueError("Output directory must be empty; choose a new path to preserve previous runs.")
    args.output.mkdir(parents=True, exist_ok=True)
    metadata = {
        "model_version": "exp01-rgb32-v1", "method": "nearest_normal_rgb_mse_v1",
        "created_utc": datetime.now(UTC).isoformat(),
        "image_size": 32, "normalization": "RGB float32 / 255; EXIF transpose; bilinear resize",
        "threshold_rule": "score > validation 95th percentile (higher)",
        "manifest_sha256": fingerprint(args.manifest),
        "source_sha256": {name: fingerprint(ROOT / name) for name in
                          ("app/baseline.py", "scripts/train_baseline.py")},
        "python": sys.version, "numpy": np.__version__, "pillow": PIL.__version__,
        "platform": platform.platform(), "processor": platform.processor(),
        "command": subprocess.list2cmdline([sys.executable, "-m", "scripts.train_baseline", *sys.argv[1:]]),
        "categories": {},
        "limitation": "Normal-only calibration; observed false-alert rate is in-sample, not an independent evaluation. No real-defect recall measured.",
        "final_test_evaluated": False, "demo_evaluated": False,
    }
    calibration_rows = []
    consumed_hash = hashlib.sha256()
    for category in CATEGORIES:
        category_started = time.perf_counter()
        groups = {}
        paths = {}
        for split in ("train", "validation"):
            paths[split] = sorted(row["image"] for row in selected
                                  if row["object"] == category and row["split"] == split)
            if not paths[split]:
                raise ValueError(f"No {split} images for {category}.")
            vectors = []
            for relative in paths[split]:
                path = (args.data / relative).resolve()
                if not path.is_relative_to(args.data.resolve()):
                    raise ValueError("Manifest image path leaves data directory.")
                data = path.read_bytes()
                consumed_hash.update(relative.encode() + b"\0" + hashlib.sha256(data).digest())
                with Image.open(io.BytesIO(data)) as image:
                    vectors.append(preprocess(image, 32))
            groups[split] = np.stack(vectors)
        scores, nearest = nearest_scores(groups["validation"], groups["train"])
        threshold = float(np.quantile(scores, 0.95, method="higher"))
        flags = scores > threshold
        artifact_path = args.output / f"{category}.npz"
        np.savez_compressed(artifact_path, references=groups["train"], paths=np.array(paths["train"]))
        values = {
            "train_images": len(paths["train"]), "validation_images": len(scores),
            "threshold": threshold, "calibration_false_alerts": int(flags.sum()),
            "calibration_false_alert_rate": float(flags.mean()),
            "median_validation_score": float(np.median(scores)),
            "artifact_sha256": fingerprint(artifact_path),
            "duration_seconds": round(time.perf_counter() - category_started, 3),
        }
        metadata["categories"][category] = values
        for index, relative in enumerate(paths["validation"]):
            calibration_rows.append({"category": category, "image": relative,
                                     "anomaly_score": float(scores[index]), "threshold": threshold,
                                     "flagged": bool(flags[index]),
                                     "nearest_reference": paths["train"][int(nearest[index])]})
        print(category, json.dumps(values), flush=True)
    metadata["consumed_images_sha256"] = consumed_hash.hexdigest()
    metadata["duration_seconds"] = round(time.perf_counter() - started, 3)
    with (args.output / "calibration.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(calibration_rows[0]))
        writer.writeheader()
        writer.writerows(calibration_rows)
    (args.output / "model.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Saved baseline: {args.output}; final-test and demo images were not opened.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/metadata/visa/project_split.csv")
    parser.add_argument("--data", type=Path, default=ROOT / "data/raw/visa")
    parser.add_argument("--output", type=Path, default=ROOT / "models/exp01")
    parser.add_argument("--predict", type=Path, help="Score this image using the saved baseline, without retraining.")
    parser.add_argument("--category", choices=CATEGORIES)
    args = parser.parse_args()
    if args.predict:
        if not args.category:
            parser.error("--category is required with --predict")
        model = Baseline(args.output, args.category)
        with Image.open(args.predict) as image:
            print(json.dumps(model.predict(image), indent=2))
    else:
        train(args)


if __name__ == "__main__":
    main()
