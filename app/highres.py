"""Higher-resolution patch distributions; EXP01/EXP02 remain unchanged."""
from pathlib import Path
from typing import Any, cast

import numpy as np
import torch
from PIL import Image, ImageOps
from scipy.ndimage import gaussian_filter
from torch.nn import functional

from app.baseline import Baseline
from app.patchmodel import FeatureExtractor, FloatArray, PatchModel


class HighResolutionExtractor(FeatureExtractor):
    def __init__(self, weights: Path, device: str = "cpu") -> None:
        super().__init__(weights, device)
        self.channels = np.sort(np.random.default_rng(42).choice(448, 100, replace=False))

    def extract(self, images: list[Image.Image]) -> FloatArray:
        arrays = [np.asarray(ImageOps.exif_transpose(image).convert("RGB").resize(
            (448, 448), Image.Resampling.BILINEAR), dtype=np.float32).transpose(2, 0, 1) / 255 for image in images]
        tensor = torch.from_numpy(np.stack(arrays)).to(self.device)
        mean = torch.tensor([.485, .456, .406], device=self.device)[None, :, None, None]
        std = torch.tensor([.229, .224, .225], device=self.device)[None, :, None, None]
        network = self.network
        with torch.inference_mode():
            x = network.maxpool(network.relu(network.bn1(network.conv1((tensor - mean) / std))))
            first = network.layer1(x)
            second = network.layer2(first)
            third = network.layer3(second)
            features = torch.cat((functional.adaptive_avg_pool2d(first, (56, 56)), second,
                                  functional.interpolate(third, size=(56, 56), mode="bilinear", align_corners=False)), dim=1)
            features = features[:, self.channels].permute(0, 2, 3, 1).reshape(len(images), 3136, 100)
        return cast(FloatArray, features.cpu().numpy().astype(np.float32))


class HighResolutionModel(PatchModel):
    def __init__(self, directory: Path, category: str, extractor: FeatureExtractor,
                 baseline: Baseline) -> None:
        super().__init__(directory, category, extractor)
        self.baseline = baseline

    def score_features(self, features: FloatArray) -> FloatArray:
        difference = features - self.mean[None]
        squared = np.einsum("bpc,pcd,bpd->bp", difference, self.precision, difference, optimize=True)
        maps = np.sqrt(np.maximum(squared, 0)).reshape(-1, 56, 56)
        return cast(FloatArray, np.stack([gaussian_filter(item, sigma=.5) for item in maps]).astype(np.float32))

    @staticmethod
    def image_scores(maps: FloatArray) -> FloatArray:
        return cast(FloatArray, maps.reshape(len(maps), -1).max(axis=1))

    def predict(self, image: Image.Image) -> dict[str, Any]:
        maps = self.score_features(self.extractor.extract([image]))
        settings = self.metadata["categories"][self.category]
        patch_score = float(self.image_scores(maps)[0]) / settings["patch_scale"]
        rgb_score = float(self.baseline.predict(image)["anomaly_score"]) / settings["rgb_scale"]
        score = max(patch_score, rgb_score) if self.metadata["fusion"] == "maximum" else patch_score
        return {"model_version": self.metadata["model_version"], "category": self.category,
                "anomaly_score": score, "threshold": self.threshold,
                "anomaly_detected": score > self.threshold, "map": maps[0],
                "pixel_threshold": self.pixel_threshold}
