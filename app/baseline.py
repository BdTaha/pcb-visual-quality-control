"""Category-specific nearest-normal-image baseline; scores are not probabilities."""
import json
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps

FloatArray = NDArray[np.float32]
CATEGORIES = ("pcb1", "pcb2", "pcb3", "pcb4")


def preprocess(image: Image.Image, size: int) -> FloatArray:
    image = ImageOps.exif_transpose(image).convert("RGB")
    image = image.resize((size, size), Image.Resampling.BILINEAR)
    return np.asarray(image, dtype=np.float32).reshape(-1) / np.float32(255)


def nearest_scores(queries: FloatArray, references: FloatArray) -> tuple[FloatArray, NDArray[np.intp]]:
    """Return mean squared RGB distance and nearest reference index per query."""
    if queries.ndim != 2 or references.ndim != 2 or queries.shape[1] != references.shape[1]:
        raise ValueError("Queries and references must have the same feature dimension.")
    if len(references) == 0:
        raise ValueError("At least one normal reference is required.")
    # Bound temporary memory and compute final distances directly to avoid cancellation.
    scores = np.empty(len(queries), dtype=np.float32)
    indices = np.empty(len(queries), dtype=np.intp)
    reference_norms = np.sum(references * references, axis=1)
    for start in range(0, len(queries), 32):
        batch = queries[start:start + 32]
        distances = (np.sum(batch * batch, axis=1)[:, None] + reference_norms[None, :]
                     - np.float32(2) * (batch @ references.T))
        nearest = np.argmin(distances, axis=1)
        scores[start:start + len(batch)] = np.mean((batch - references[nearest]) ** 2, axis=1)
        indices[start:start + len(batch)] = nearest
    return scores, indices


class Baseline:
    def __init__(self, directory: Path, category: str):
        if category not in CATEGORIES:
            raise ValueError(f"Category must be one of {CATEGORIES}.")
        self.category = category
        self.metadata = json.loads((directory / "model.json").read_text(encoding="utf-8"))
        if self.metadata["method"] != "nearest_normal_rgb_mse_v1":
            raise ValueError("Unsupported baseline artifact.")
        with np.load(directory / f"{category}.npz", allow_pickle=False) as artifact:
            self.references = artifact["references"].astype(np.float32)
            self.paths = artifact["paths"].tolist()
        size = int(self.metadata["image_size"])
        if self.references.shape != (len(self.paths), size * size * 3) or not self.paths:
            raise ValueError("Invalid reference bank shape.")
        if not np.isfinite(self.references).all():
            raise ValueError("Reference bank contains non-finite values.")

    def predict(self, image: Image.Image) -> dict[str, Any]:
        features = preprocess(image, int(self.metadata["image_size"]))[None, :]
        scores, indices = nearest_scores(features, self.references)
        threshold = float(self.metadata["categories"][self.category]["threshold"])
        score = float(scores[0])
        return {
            "model_version": self.metadata["model_version"],
            "category": self.category,
            "anomaly_score": score,
            "threshold": threshold,
            "anomaly_detected": score > threshold,
            "nearest_reference": self.paths[int(indices[0])],
            "decision": "manual_review",
            "message": "Baseline score only; no calibrated probability or validated defect recall.",
        }
