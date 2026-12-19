"""Our own neural networks, designed here and trained from random initialization.

No pretrained weights or third-party model architectures are used. Weights are stored as
plain NumPy arrays (``allow_pickle=False``) with a SHA-256 checksum, so loading a model never
executes serialized code.
"""
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray
from PIL import Image, ImageOps
from torch import nn


class ConvBlock(nn.Sequential):
    """Two 3x3 convolutions with batch normalization, then 2x2 max pooling."""

    def __init__(self, inputs: int, outputs: int):
        super().__init__(
            nn.Conv2d(inputs, outputs, 3, padding=1, bias=False), nn.BatchNorm2d(outputs), nn.ReLU(inplace=True),
            nn.Conv2d(outputs, outputs, 3, padding=1, bias=False), nn.BatchNorm2d(outputs), nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
        )


class SmallCNN(nn.Module):
    """Compact image classifier: stacked ConvBlocks, global average pooling, linear head."""

    def __init__(self, classes: int, widths: Sequence[int] = (16, 32, 64, 128), dropout: float = .2):
        super().__init__()
        blocks, previous = [], 3
        for width in widths:
            blocks.append(ConvBlock(previous, width))
            previous = width
        self.features = nn.Sequential(*blocks)
        self.head = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(dropout),
                                  nn.Linear(previous, classes))
        for module in self.modules():
            if isinstance(module, nn.Conv2d):
                nn.init.kaiming_normal_(module.weight, nonlinearity="relu")

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.head(self.features(x))  # type: ignore[no-any-return]


class TabularNet(nn.Module):
    """Multi-layer perceptron for hand-designed feature vectors (standardized inside the model)."""

    mean: torch.Tensor
    scale: torch.Tensor

    def __init__(self, inputs: int, outputs: int, hidden: Sequence[int] = (128, 64), dropout: float = .3):
        super().__init__()
        self.register_buffer("mean", torch.zeros(inputs))
        self.register_buffer("scale", torch.ones(inputs))
        layers: list[nn.Module] = []
        previous = inputs
        for width in hidden:
            layers += [nn.Linear(previous, width), nn.BatchNorm1d(width), nn.ReLU(inplace=True), nn.Dropout(dropout)]
            previous = width
        layers.append(nn.Linear(previous, outputs))
        self.layers = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.layers((x - self.mean) / self.scale)  # type: ignore[no-any-return]


def build(metadata: dict[str, Any]) -> nn.Module:
    architecture = metadata["architecture"]
    if architecture == "SmallCNN":
        return SmallCNN(len(metadata["labels"]), metadata["widths"], metadata.get("dropout", .2))
    if architecture == "TabularNet":
        return TabularNet(metadata["inputs"], metadata["outputs"], metadata["hidden"], metadata.get("dropout", .3))
    raise ValueError(f"Unknown architecture {architecture!r}")


def save(network: nn.Module, directory: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    """Write weights as NumPy arrays plus model.json carrying their checksum."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "weights.npz"
    arrays = {name.replace(".", "__"): value.detach().cpu().numpy() for name, value in network.state_dict().items()}
    np.savez_compressed(path, **arrays)
    metadata = {**metadata, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "parameters": int(sum(p.numel() for p in network.parameters())),
                "pretrained_weights": None}
    (directory / "model.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata


def load(directory: Path, version: str) -> tuple[nn.Module, dict[str, Any]]:
    metadata: dict[str, Any] = json.loads((directory / "model.json").read_text())
    path = directory / "weights.npz"
    with path.open("rb") as stream:
        if metadata.get("version") != version or hashlib.file_digest(stream, "sha256").hexdigest() != metadata["sha256"]:
            raise ValueError(f"Unexpected model version or checksum in {directory}")
    network = build(metadata)
    with np.load(path, allow_pickle=False) as data:
        state = {name.replace("__", "."): torch.from_numpy(data[name]) for name in data.files}
    network.load_state_dict(state, strict=True)
    network.eval()
    return network, metadata


def to_tensor(image: Image.Image, resize: int, crop: int, mean: Sequence[float], std: Sequence[float]) -> torch.Tensor:
    """Resize the whole image to resize x resize, then keep the central crop x crop square."""
    rgb = ImageOps.exif_transpose(image).convert("RGB").resize((resize, resize), Image.Resampling.BILINEAR)
    offset = (resize - crop) // 2
    array: NDArray[np.float32] = np.asarray(rgb, dtype=np.float32)[offset:offset + crop, offset:offset + crop]
    normalized = (array / 255 - np.asarray(mean, dtype=np.float32)) / np.asarray(std, dtype=np.float32)
    return torch.from_numpy(normalized.transpose(2, 0, 1).copy())


class ImageClassifier:
    """Runtime wrapper for a trained SmallCNN."""

    def __init__(self, directory: Path, version: str):
        self.network, self.metadata = load(directory, version)
        self.labels: list[str] = list(self.metadata["labels"])
        self.version = version

    @torch.inference_mode()
    def probabilities(self, images: Sequence[Image.Image]) -> NDArray[np.float64]:
        resize, crop = self.metadata["resize"], self.metadata["image_size"]
        mean, std = self.metadata["mean"], self.metadata["std"]
        batch = torch.stack([to_tensor(image, resize, crop, mean, std) for image in images])
        return torch.softmax(self.network(batch), dim=1).double().numpy()

    def predict(self, image: Image.Image) -> dict[str, Any]:
        probabilities = self.probabilities([image])[0]
        best = int(probabilities.argmax())
        return {"version": self.version, "label": self.labels[best], "confidence": float(probabilities[best]),
                "probabilities": {label: float(p) for label, p in zip(self.labels, probabilities)}}
