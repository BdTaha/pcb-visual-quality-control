"""Render model maps without persisting the uploaded photograph."""
import base64
import io
from typing import Any

import numpy as np
from PIL import Image
from scipy.ndimage import find_objects, label


def encode_png(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def localization_payload(prediction: dict[str, Any]) -> dict[str, Any]:
    scores = np.asarray(Image.fromarray(prediction["map"]).resize((224, 224), Image.Resampling.BILINEAR))
    threshold = float(prediction["pixel_threshold"])
    ratio = scores / max(threshold, 1e-8)
    flagged = ratio > 1
    intensity = np.clip(ratio / 1.5, 0, 1)
    colors = np.stack((255 * intensity, 50 * (1 - intensity), 255 * (1 - intensity)), axis=-1).astype(np.uint8)
    overlay = np.zeros((224, 224, 4), dtype=np.uint8)
    overlay[:, :, 0] = 255
    overlay[:, :, 3] = np.where(flagged, np.clip((ratio - 1) * 160 + 80, 80, 200), 0).astype(np.uint8)
    components, _ = label(flagged)
    boxes = []
    for component, box in enumerate(find_objects(components), start=1):
        if box is None or np.sum(components[box] == component) < 16:
            continue
        y, x = box
        boxes.append({"x": x.start / 224, "y": y.start / 224,
                      "width": (x.stop - x.start) / 224, "height": (y.stop - y.start) / 224})
    return {"grid_size": 224, "heatmap_data_url": encode_png(Image.fromarray(colors)),
            "overlay_data_url": encode_png(Image.fromarray(overlay)),
            "regions": boxes[:20], "flagged_area_fraction": float(flagged.mean()),
            "pixel_threshold": threshold,
            "model_version": prediction.get("localization_model_version", prediction.get("model_version")),
            "notice": "Estimated anomaly regions, not defect types or validated severity. Red overlay marks patch scores above the normal pixel threshold. " + prediction.get("localization_notice", "")}
