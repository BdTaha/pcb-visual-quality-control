"""Create project splits without altering Amazon's manifest."""
import csv
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "data/metadata/visa"


def main():
    with (META / "pcb_manifest.csv").open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    rng = random.Random(42)
    validation = set()
    for category in ("pcb1", "pcb2", "pcb3", "pcb4"):
        train = sorted(r["image"] for r in rows if r["object"] == category and r["split"] == "train")
        validation.update(rng.sample(train, round(len(train) * 0.1)))
    test = sorted(r["image"] for r in rows if r["split"] == "test")
    demo = set(rng.sample(test, 3))
    for row in rows:
        row["official_split"] = row["split"]
        row["split"] = ("demo" if row["image"] in demo else "final_test") if row["split"] == "test" else ("validation" if row["image"] in validation else "train")
    assert len({r["image"] for r in rows}) == len(rows)
    assert all(r["label"] == "normal" for r in rows if r["split"] in {"train", "validation"})
    with (META / "project_split.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = {"seed": 42, "counts": dict(Counter(r["split"] for r in rows)),
               "note": "Project split, not the unchanged official benchmark. Demo cases excluded from final test."}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
