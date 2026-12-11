"""Extract VisA safely and verify the official split; requires Pillow."""
import csv
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data/archives/VisA_20220922.tar"
DEST = ROOT / "data/raw/visa"
META = ROOT / "data/metadata/visa"


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    with tarfile.open(ARCHIVE) as archive:
        members = archive.getmembers()
        for member in members:
            target = (DEST / member.name).resolve()
            if not target.is_relative_to(DEST.resolve()):
                raise ValueError(f"Unsafe archive path: {member.name}")
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"Unsupported archive entry: {member.name}")
        archive.extractall(DEST, members=members)
    print("Extraction complete", flush=True)

    with (META / "1cls.csv").open(newline="", encoding="utf-8-sig") as source:
        rows = list(csv.DictReader(source))
    counts = Counter()
    seen = set()
    pcb_rows = []
    for row in rows:
        if row["image"] in seen:
            raise ValueError(f"Duplicate image: {row['image']}")
        seen.add(row["image"])
        for field in ("image", "mask"):
            if row[field]:
                path = (DEST / row[field]).resolve()
                if not path.is_relative_to(DEST.resolve()):
                    raise ValueError(f"Unsafe manifest path: {path}")
                with Image.open(path) as image:
                    image.verify()
        counts[(row["object"], row["split"], row["label"])] += 1
        if row["object"] in {"pcb1", "pcb2", "pcb3", "pcb4"}:
            pcb_rows.append(row)
    with (META / "pcb_manifest.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(pcb_rows)
    digest = hashlib.file_digest(ARCHIVE.open("rb"), "sha256").hexdigest()
    report = {
        "archive_sha256_local": digest,
        "checksum_note": "Local fingerprint only; not compared with a publisher checksum.",
        "images_verified": len(rows),
        "pcb_images": len(pcb_rows),
        "counts": [dict(object=obj, split=split, label=label, count=count)
                   for (obj, split, label), count in sorted(counts.items())],
    }
    (META / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
