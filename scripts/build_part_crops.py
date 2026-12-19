"""Build the component-type dataset from hand-annotated reference boards.

Each part is annotated once per PCB family (data/metadata/parts/reference_boxes.json). Every other
photo of that family is aligned to the reference with FFT phase correlation, the boxes are shifted
accordingly and square crops are saved. Background crops (bare board, table) are sampled away from
all parts. Operator-labelled crops (data/runtime/part_labels/<class>/, data/parts/labelled/<class>/) are added to training.

Output: data/parts/crops.npz with uint8 crops and labels, split by source photo.
"""
import csv
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw/visa"
SPEC = ROOT / "data/metadata/parts/reference_boxes.json"
OUT = ROOT / "data/parts"
# Operator-labelled crops saved by the app (POST /api/parts/labels) and any manually added ones.
LABELLED = [ROOT / "data/runtime/part_labels", OUT / "labelled"]
SIZE = 72          # stored crop size; training takes random 64x64 crops
MARGIN = 1.3       # square side = MARGIN * longest box side
SCALE = 4          # alignment works at 1/4 resolution
PER_FAMILY = {"train": 160, "validation": 30, "final_test": 50}
BACKGROUND_PER_IMAGE = 4


def gray(image: Image.Image) -> np.ndarray:
    small = image.convert("L").resize((image.width // SCALE, image.height // SCALE), Image.Resampling.BILINEAR)
    array = np.asarray(small, dtype=np.float32)
    array = array - array.mean()
    window = np.outer(np.hanning(array.shape[0]), np.hanning(array.shape[1]))
    return np.asarray(array * window, dtype=np.float32)


def shift(reference: np.ndarray, moving: np.ndarray) -> tuple[int, int]:
    """Translation (dy, dx) in full-resolution pixels that maps reference coordinates onto `moving`."""
    spectrum = np.fft.fft2(moving) * np.conj(np.fft.fft2(reference))
    correlation = np.fft.ifft2(spectrum / (np.abs(spectrum) + 1e-6)).real
    dy, dx = np.unravel_index(correlation.argmax(), correlation.shape)
    h, w = correlation.shape
    dy = dy - h if dy > h // 2 else dy
    dx = dx - w if dx > w // 2 else dx
    return int(dy) * SCALE, int(dx) * SCALE


def square(box: list[float], margin: float = MARGIN) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    side = max(x1 - x0, y1 - y0) * margin
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return round(cx - side / 2), round(cy - side / 2), round(cx + side / 2), round(cy + side / 2)


def crop(image: Image.Image, box: tuple[int, int, int, int]) -> np.ndarray:
    # PIL pads out-of-image areas with black, which matches parts close to the photo edge.
    return np.asarray(image.crop(box).resize((SIZE, SIZE), Image.Resampling.BILINEAR), dtype=np.uint8)


def overlaps(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return w * h / ((a[2] - a[0]) * (a[3] - a[1]))


def main() -> None:
    spec = json.loads(SPEC.read_text())
    classes: list[str] = spec["classes"]
    with (ROOT / "data/metadata/visa/project_split.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["label"] == "normal"]
    rng = np.random.default_rng(7)
    jobs = []
    for family, entry in spec["families"].items():
        for split, count in PER_FAMILY.items():
            paths = sorted(r["image"] for r in rows if r["object"] == family and r["split"] == split
                           and r["image"] != entry["reference"])
            jobs += [(family, split, p) for p in rng.choice(paths, min(count, len(paths)), replace=False)]
        jobs.append((family, "train", entry["reference"]))
    references = {}
    for family, entry in spec["families"].items():
        with Image.open(DATA / entry["reference"]) as image:
            references[family] = gray(image.convert("RGB"))

    def process(job: tuple[str, str, str]) -> tuple[str, list[np.ndarray], list[int], list[float]]:
        family, split, path = job
        entry = spec["families"][family]
        seed = int.from_bytes(path.encode()[-8:], "little")
        local = np.random.default_rng(seed)
        with Image.open(DATA / path) as opened:
            image = opened.convert("RGB")
        dy, dx = shift(references[family], gray(image))
        crops, labels, sizes = [], [], []
        boxes = []
        for name, *box in entry["parts"]:
            moved = [box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy]
            boxes.append(square(moved, 1.0))
            # Jitter scale and position a little so the network tolerates loose user selections.
            jitter = local.uniform(-.06, .06, 4) * max(box[2] - box[0], box[3] - box[1])
            target = square([v + j for v, j in zip(moved, jitter)], MARGIN * local.uniform(.9, 1.25))
            crops.append(crop(image, target))
            labels.append(classes.index(name))
            sizes.append(target[2] - target[0])
        added = 0
        while added < BACKGROUND_PER_IMAGE:
            side = int(local.uniform(40, 260))
            if local.random() < .75:  # mostly bare board, sometimes table/background
                x0, y0, x1, y1 = (v + d for v, d in zip(entry["board"], (dx, dy, dx, dy)))
            else:
                x0, y0, x1, y1 = 0, 0, image.width, image.height
            x = int(local.uniform(x0, max(x0 + 1, x1 - side)))
            y = int(local.uniform(y0, max(y0 + 1, y1 - side)))
            candidate = (x, y, x + side, y + side)
            if any(overlaps(candidate, b) > .08 or overlaps(b, candidate) > .3 for b in boxes):
                continue
            crops.append(crop(image, candidate))
            labels.append(0)
            sizes.append(side)
            added += 1
        return split, crops, labels, [dy, dx]

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(process, jobs))
    data: dict[str, list] = {f"{s}_{k}": [] for s in PER_FAMILY for k in ("x", "y")}
    shifts = []
    for split, crops, labels, offset in results:
        data[f"{split}_x"] += crops
        data[f"{split}_y"] += labels
        shifts.append(offset)
    extra = 0
    for index, name in enumerate(classes):
        paths = [path for labelled in LABELLED if (labelled / name).is_dir() for path in sorted((labelled / name).glob("*.png"))]
        for path in paths:
            with Image.open(path) as image:
                data["train_x"].append(np.asarray(image.convert("RGB").resize((SIZE, SIZE)), dtype=np.uint8))
            data["train_y"].append(index)
            extra += 1
    OUT.mkdir(parents=True, exist_ok=True)
    arrays = {k: np.stack(v) if k.endswith("_x") else np.asarray(v, dtype=np.int64) for k, v in data.items()}
    np.savez_compressed(OUT / "crops.npz", classes=np.asarray(classes), **arrays)
    largest = np.abs(np.asarray(shifts)).max(axis=0).tolist()
    print(f"{len(jobs)} photos, largest alignment shift (dy, dx) = {largest}, {extra} user-labelled crops")
    for split in PER_FAMILY:
        counts = np.bincount(arrays[f"{split}_y"], minlength=len(classes))
        print(split, dict(zip(classes, counts.tolist())))


if __name__ == "__main__":
    main()
