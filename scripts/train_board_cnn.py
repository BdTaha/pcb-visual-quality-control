"""Train our own CNN (random initialization) to recognize the PCB family: PCB1-PCB4.

Training: official-train normal photos. Model selection: validation normals.
Report: the 799-image historical final test (normal and defective boards), never used for fitting.
"""
import csv
import json
from pathlib import Path

import numpy as np

from app.baseline import CATEGORIES
from app.ournet import ImageClassifier, save
from scripts.cnn_training import channel_stats, confusion, load_resized, predict, train

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw/visa"
OUT = ROOT / "models/board_cnn"
VERSION = "board-cnn-v1"
RESIZE, CROP, WIDTHS = 144, 128, (16, 32, 64, 128)


def main() -> None:
    with (ROOT / "data/metadata/visa/project_split.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    splits = {name: [r for r in rows if r["split"] == name] for name in ("train", "validation", "final_test")}
    arrays = {}
    for name, items in splits.items():
        print(f"Loading {len(items)} {name} images", flush=True)
        arrays[name] = (load_resized([DATA / r["image"] for r in items], RESIZE),
                        np.asarray([CATEGORIES.index(r["object"]) for r in items]))
    mean, std = channel_stats(arrays["train"][0])
    network = train(*arrays["train"], classes=4, widths=WIDTHS, crop=CROP, mean=mean, std=std,
                    epochs=8, validation=arrays["validation"])
    metadata = save(network, OUT, {
        "version": VERSION, "architecture": "SmallCNN", "widths": list(WIDTHS), "labels": list(CATEGORIES),
        "resize": RESIZE, "image_size": CROP, "mean": mean, "std": std,
        "training": "Random initialization; VisA official-train normal photos; 8 epochs AdamW; crop/colour/noise augmentation.",
        "source": "Amazon Science VisA, CC BY 4.0"})
    runtime = ImageClassifier(OUT, VERSION)
    report: dict[str, object] = {"version": VERSION, "parameters": metadata["parameters"], "labels": list(CATEGORIES)}
    for name in ("validation", "final_test"):
        images, actual = arrays[name]
        predicted = predict(runtime.network, images, CROP, mean, std).argmax(1)
        entry = {"images": len(actual), "correct": int((predicted == actual).sum()),
                 "accuracy": float((predicted == actual).mean()), "confusion": confusion(actual, predicted, 4)}
        if name == "final_test":
            defective = np.asarray([r["label"] == "anomaly" for r in splits[name]])
            entry["defective_boards_correct"] = f"{int((predicted == actual)[defective].sum())}/{int(defective.sum())}"
        report[name] = entry
    report["protocol"] = ("Fitted on official-train normals only; best epoch chosen on validation normals; "
                          "final_test (400 normal + 399 defective historical images) evaluated once.")
    print(json.dumps(report, indent=2))
    (ROOT / "reports/board_cnn.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
