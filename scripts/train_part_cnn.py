"""Train our own CNN (random initialization) to name the electronic component in a crop.

Run scripts.build_part_crops first. Splits follow the photo split: crops of the same photo never
appear in two splits. Validation selects the epoch; final_test is reported once.
"""
import json
from pathlib import Path

import numpy as np

from app.ournet import ImageClassifier, save
from scripts.cnn_training import channel_stats, confusion, predict, train

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "models/part_cnn"
VERSION = "part-cnn-v1"
RESIZE, CROP, WIDTHS = 72, 64, (24, 48, 96, 192)


def main() -> None:
    with np.load(ROOT / "data/parts/crops.npz", allow_pickle=False) as data:
        arrays = {k: data[k] for k in data.files}
    classes = arrays.pop("classes").tolist()
    mean, std = channel_stats(arrays["train_x"])
    network = train(arrays["train_x"], arrays["train_y"], classes=len(classes), widths=WIDTHS, crop=CROP,
                    mean=mean, std=std, epochs=12, flips=True, rate=4e-3,
                    validation=(arrays["validation_x"], arrays["validation_y"]))
    metadata = save(network, OUT, {
        "version": VERSION, "architecture": "SmallCNN", "widths": list(WIDTHS), "labels": classes,
        "resize": RESIZE, "image_size": CROP, "mean": mean, "std": std,
        "training": "Random initialization; crops transferred from hand-annotated reference boards; "
                    "12 epochs AdamW, class-balanced loss, crop/flip/colour/noise augmentation.",
        "source": "Amazon Science VisA, CC BY 4.0; component annotations by the project team"})
    runtime = ImageClassifier(OUT, VERSION)
    report: dict[str, object] = {"version": VERSION, "parameters": metadata["parameters"], "labels": classes}
    for split in ("validation", "final_test"):
        x, actual = arrays[f"{split}_x"], arrays[f"{split}_y"]
        predicted = predict(runtime.network, x, CROP, mean, std).argmax(1)
        per_class = {name: f"{int(((predicted == actual) & (actual == i)).sum())}/{int((actual == i).sum())}"
                     for i, name in enumerate(classes)}
        report[split] = {"crops": len(actual), "accuracy": float((predicted == actual).mean()),
                         "per_class_correct": per_class, "confusion": confusion(actual, predicted, len(classes))}
    report["protocol"] = ("Crops from different photos per split (VisA official train / validation / final-test "
                          "normals). The same four board designs appear in every split, so this measures new "
                          "photos of known boards, not unseen board designs.")
    print(json.dumps({k: v for k, v in report.items()}, indent=2))
    (ROOT / "reports/part_cnn.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
