"""Render model maps without persisting the uploaded photograph."""
import base64
import io
from typing import Any

import numpy as np
from PIL import Image
from scipy.ndimage import find_objects, label

ZONE = 32            # part-sized zone, in cells of the 224 x 224 map (about 14% of the photo)
PEAKS_PER_AREA = 3   # strongest peaks kept inside one large flagged area
MAX_ZONES = 6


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
        inside = components == component
        if max(y.stop - y.start, x.stop - x.start) <= ZONE:
            peak = float(ratio[inside].max())
            boxes.append({"x": x.start / 224, "y": y.start / 224, "width": (x.stop - x.start) / 224,
                          "height": (y.stop - y.start) / 224, "score": peak})
            continue
        # A large flagged area would outline most of the board. Split it into its strongest
        # peaks, each with a part-sized box, so every zone points at one place.
        remaining = np.where(inside, ratio, 0.0)
        for _ in range(PEAKS_PER_AREA):
            py, px = np.unravel_index(remaining.argmax(), remaining.shape)
            peak = float(remaining[py, px])
            if peak <= 1:
                break
            top, left = int(np.clip(py - ZONE // 2, 0, 224 - ZONE)), int(np.clip(px - ZONE // 2, 0, 224 - ZONE))
            boxes.append({"x": left / 224, "y": top / 224, "width": ZONE / 224, "height": ZONE / 224, "score": peak})
            remaining[max(0, py - ZONE):py + ZONE, max(0, px - ZONE):px + ZONE] = 0
    boxes.sort(key=lambda zone: -zone["score"])
    return {"grid_size": 224, "heatmap_data_url": encode_png(Image.fromarray(colors)),
            "overlay_data_url": encode_png(Image.fromarray(overlay)),
            "regions": boxes[:MAX_ZONES], "flagged_area_fraction": float(flagged.mean()),
            "pixel_threshold": threshold,
            "model_version": prediction.get("localization_model_version", prediction.get("model_version")),
            "notice": "Estimated anomaly regions, not defect types or validated severity. Red overlay marks patch scores above the normal pixel threshold. " + prediction.get("localization_notice", "")}


def classify_regions(image: Image.Image, regions: list[dict[str, float]], classifier: Any) -> list[dict[str, Any]]:
    """Name the component under each anomaly region with our component CNN."""
    if not regions:
        return []
    width, height = image.size
    crops = []
    for region in regions:
        side = max(region["width"] * width, region["height"] * height, .05 * max(width, height)) * 1.3
        cx, cy = (region["x"] + region["width"] / 2) * width, (region["y"] + region["height"] / 2) * height
        crops.append(image.crop((round(cx - side / 2), round(cy - side / 2), round(cx + side / 2), round(cy + side / 2))))
    probabilities = classifier.probabilities(crops)
    labels = classifier.labels
    return [{**region, "component": labels[int(p.argmax())], "component_confidence": float(p.max())}
            for region, p in zip(regions, probabilities)]
