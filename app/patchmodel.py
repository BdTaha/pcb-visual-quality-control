"""PaDiM-style normal patch distributions using frozen ImageNet ResNet18 features."""
import json
from pathlib import Path
from typing import Any, cast

import numpy as np
import torch
from numpy.typing import NDArray
from PIL import Image, ImageOps
from scipy.ndimage import gaussian_filter
from torch.nn import functional
from torchvision.models import resnet18

FloatArray = NDArray[np.float32]


class FeatureExtractor:
    def __init__(self, weights: Path, device: str = "cpu") -> None:
        self.device = torch.device(device)
        self.network = resnet18(weights=None)
        self.network.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
        self.network.to(self.device).eval()
        self.channels = np.sort(np.random.default_rng(42).choice(448, 64, replace=False))

    def extract(self, images: list[Image.Image]) -> FloatArray:
        arrays = [np.asarray(ImageOps.exif_transpose(image).convert("RGB").resize(
            (224, 224), Image.Resampling.BILINEAR), dtype=np.float32).transpose(2, 0, 1) / 255 for image in images]
        tensor = torch.from_numpy(np.stack(arrays)).to(self.device)
        mean = torch.tensor([.485, .456, .406], device=self.device)[None, :, None, None]
        std = torch.tensor([.229, .224, .225], device=self.device)[None, :, None, None]
        network = self.network
        with torch.inference_mode():
            x = network.maxpool(network.relu(network.bn1(network.conv1((tensor - mean) / std))))
            first = network.layer1(x)
            second = network.layer2(first)
            third = network.layer3(second)
            features = torch.cat((functional.adaptive_avg_pool2d(first, (28, 28)), second,
                                  functional.interpolate(third, size=(28, 28), mode="bilinear", align_corners=False)), dim=1)
            features = features[:, self.channels].permute(0, 2, 3, 1).reshape(len(images), 784, 64)
        return cast(FloatArray, features.cpu().numpy().astype(np.float32))


class PatchModel:
    def __init__(self, directory: Path, category: str, extractor: FeatureExtractor) -> None:
        self.category = category
        self.extractor = extractor
        self.metadata = json.loads((directory / "model.json").read_text(encoding="utf-8"))
        with np.load(directory / f"{category}.npz", allow_pickle=False) as archive:
            self.mean = archive["mean"]
            self.precision = archive["precision"]
        self.threshold = float(self.metadata["categories"][category]["threshold"])
        self.pixel_threshold = float(self.metadata["categories"][category]["pixel_threshold"])

    def score_features(self, features: FloatArray) -> FloatArray:
        difference = features - self.mean[None]
        squared = np.einsum("bpc,pcd,bpd->bp", difference, self.precision, difference, optimize=True)
        maps = np.sqrt(np.maximum(squared, 0)).reshape(-1, 28, 28)
        return cast(FloatArray, np.stack([gaussian_filter(item, sigma=1) for item in maps]).astype(np.float32))

    @staticmethod
    def image_scores(maps: FloatArray) -> FloatArray:
        flat = maps.reshape(len(maps), -1)
        return cast(FloatArray, np.sort(flat, axis=1)[:, -8:].mean(axis=1))

    def predict(self, image: Image.Image) -> dict[str, Any]:
        maps = self.score_features(self.extractor.extract([image]))
        score = float(self.image_scores(maps)[0])
        return {"model_version": self.metadata["model_version"], "category": self.category,
                "anomaly_score": score, "threshold": self.threshold,
                "anomaly_detected": score > self.threshold, "map": maps[0],
                "pixel_threshold": self.pixel_threshold}
