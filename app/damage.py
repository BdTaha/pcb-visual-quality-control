"""Supervised damage assessment from the RGB result and local appearance changes."""
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps
from scipy.ndimage import uniform_filter

from app.baseline import CATEGORIES

SIZE = 384
VERSION = "visa-damage-v1"
Pixels = NDArray[np.uint8]


def pixels(image: Image.Image) -> Pixels:
    rgb = ImageOps.exif_transpose(image).convert("RGB").resize((SIZE, SIZE), Image.Resampling.BILINEAR)
    return np.asarray(rgb, dtype=np.uint8)


def features(image: Image.Image, category: str, ratio: float, template: Pixels) -> NDArray[np.float32]:
    """Summarize location, extent and contrast relative to a normal board of this family."""
    center, spread = template.astype(np.float32)
    delta = pixels(image) - center
    residual = delta / (spread + 6)
    strength = np.abs(residual).max(axis=2)
    values = [ratio, *(float(c == category) for c in CATEGORIES)]
    for field in (strength, residual.mean(axis=2), -residual.mean(axis=2),
                  np.ptp(residual, axis=2), np.abs(delta).max(axis=2)):
        for width in (1, 5, 17):
            smoothed = uniform_filter(field, size=width)
            top = np.partition(smoothed.ravel(), -256)[-256:]
            values.extend([float(top.max()), float(top.mean()), float(smoothed.std())])
            y, x = np.unravel_index(smoothed.argmax(), smoothed.shape)
            values.extend([float(y), float(x)])
    for side in (4, 8):
        cells = strength.reshape(side, SIZE // side, side, SIZE // side)
        values.extend(cells.max(axis=(1, 3)).ravel().tolist())
    return np.asarray(values, dtype=np.float32)


class DamageModel:
    """Read numeric tree arrays only. No executable model serialization."""

    version = VERSION

    def __init__(self, directory: Path):
        metadata = json.loads((directory / "model.json").read_text())
        path = directory / "forest.npz"
        with path.open("rb") as stream:
            if metadata["version"] != VERSION or hashlib.file_digest(stream, "sha256").hexdigest() != metadata["sha256"]:
                raise ValueError("Unexpected damage model version or checksum")
        with np.load(path, allow_pickle=False) as data:
            self.templates = data["templates"]
            self.nodes = data["nodes"]
            self.roots = data["roots"]
            self.votes = data["votes"]
            self.labels = data["labels"]

    def scores(self, vector: NDArray[np.float32]) -> NDArray[np.float64]:
        # Traverse all trees in parallel. A leaf points back to itself.
        indices = self.roots
        for _ in range(32):
            feature, threshold, left, right = self.nodes[indices].T
            following = np.where(vector[feature.astype(int)] <= threshold, left, right).astype(int)
            if np.array_equal(indices, following):
                break
            indices = following
        else:
            raise ValueError("Invalid damage forest depth")
        return np.asarray(self.votes[indices].mean(axis=0), dtype=np.float64)

    def predict(self, image: Image.Image, category: str, ratio: float) -> dict[str, Any]:
        vector = features(image, category, ratio, self.templates[CATEGORIES.index(category)])
        scores = self.scores(vector)
        damaged = bool(scores[0] >= .5)
        best = int(np.argmax(scores[1:]))
        return {
            "version": VERSION,
            "damage_detected": damaged,
            "damage_score": float(scores[0]),
            "suggested_type": str(self.labels[best]) if damaged and scores[best + 1] >= .35 else None,
        }


NET_VERSION = "damage-net-v1"


class DamageNet:
    """Our own multi-output network (app/ournet.TabularNet) on the same features as DamageModel."""

    version = NET_VERSION

    def __init__(self, directory: Path):
        from app.ournet import load

        self.network, metadata = load(directory, NET_VERSION)
        path = directory / "templates.npz"
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != metadata["templates_sha256"]:
                raise ValueError("Unexpected damage templates checksum")
        with np.load(path, allow_pickle=False) as data:
            self.templates = data["templates"]
        self.labels = np.asarray(metadata["labels"])

    def scores(self, vector: NDArray[np.float32]) -> NDArray[np.float64]:
        import torch

        with torch.inference_mode():
            logits = self.network(torch.from_numpy(np.asarray(vector, dtype=np.float32))[None])
            return np.asarray(torch.sigmoid(logits)[0].double().numpy())

    def predict(self, image: Image.Image, category: str, ratio: float) -> dict[str, Any]:
        vector = features(image, category, ratio, self.templates[CATEGORIES.index(category)])
        scores = self.scores(vector)
        damaged = bool(scores[0] >= .5)
        best = int(np.argmax(scores[1:]))
        return {
            "version": NET_VERSION,
            "damage_detected": damaged,
            "damage_score": float(scores[0]),
            "suggested_type": str(self.labels[best]) if damaged and scores[best + 1] >= .35 else None,
        }
