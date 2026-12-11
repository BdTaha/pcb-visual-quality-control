"""Estimate the closest supported PCB category using normal reference banks."""
from typing import Any

from PIL import Image

from app.baseline import CATEGORIES, Baseline


def identify_and_score(image: Image.Image, models: dict[str, Baseline]) -> dict[str, Any]:
    if set(models) != set(CATEGORIES):
        raise ValueError("Automatic category selection requires all four reference banks.")
    configurations = {(model.metadata["model_version"], model.metadata["image_size"])
                      for model in models.values()}
    if len(configurations) != 1:
        raise ValueError("Category reference banks must use the same model version and preprocessing.")
    predictions = [models[category].predict(image) for category in CATEGORIES]
    return min(predictions, key=lambda prediction: float(prediction["anomaly_score"]))
