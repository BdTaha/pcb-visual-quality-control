"""Shared training loop for our from-scratch CNNs (no pretrained weights)."""
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn

from app.ournet import SmallCNN

Loader = Callable[[Path], Image.Image]


def load_resized(paths: Sequence[Path], size: int, workers: int = 8) -> np.ndarray:
    """Decode images once, at a reduced size, into a uint8 array (N, size, size, 3)."""
    def one(path: Path) -> np.ndarray:
        with Image.open(path) as image:
            image.draft("RGB", (size * 2, size * 2))  # fast JPEG downscaling
            rgb = ImageOps.exif_transpose(image).convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
            return np.asarray(rgb, dtype=np.uint8)
    with ThreadPoolExecutor(workers) as pool:
        return np.stack(list(pool.map(one, paths)))


def channel_stats(images: np.ndarray) -> tuple[list[float], list[float]]:
    values = images.reshape(-1, 3).astype(np.float64) / 255
    return values.mean(axis=0).round(4).tolist(), values.std(axis=0).round(4).tolist()


def augment(batch: torch.Tensor, crop: int, generator: torch.Generator, flips: bool) -> torch.Tensor:
    """Random crop, brightness/contrast/colour jitter and sensor noise on a (B,3,H,W) batch in [0,1]."""
    b, _, h, w = batch.shape
    ys = torch.randint(0, h - crop + 1, (b,), generator=generator)
    xs = torch.randint(0, w - crop + 1, (b,), generator=generator)
    out = torch.stack([batch[i, :, y:y + crop, x:x + crop] for i, (y, x) in enumerate(zip(ys.tolist(), xs.tolist()))])
    brightness = 1 + (torch.rand(b, 1, 1, 1, generator=generator) - .5) * .4
    contrast = 1 + (torch.rand(b, 1, 1, 1, generator=generator) - .5) * .4
    tint = 1 + (torch.rand(b, 3, 1, 1, generator=generator) - .5) * .1
    mean = out.mean(dim=(1, 2, 3), keepdim=True)
    out = ((out - mean) * contrast + mean) * brightness * tint
    out = out + torch.randn(out.shape, generator=generator) * .02
    if flips:
        flip = torch.rand(b, generator=generator) < .5
        out[flip] = out[flip].flip(3)
        flip = torch.rand(b, generator=generator) < .5
        out[flip] = out[flip].flip(2)
    return out.clamp(0, 1)


def to_input(images: np.ndarray, mean: Sequence[float], std: Sequence[float]) -> torch.Tensor:
    return torch.from_numpy(images).permute(0, 3, 1, 2).float() / 255


def normalize(x: torch.Tensor, mean: Sequence[float], std: Sequence[float]) -> torch.Tensor:
    return (x - torch.tensor(mean).view(1, 3, 1, 1)) / torch.tensor(std).view(1, 3, 1, 1)


def center(x: torch.Tensor, crop: int) -> torch.Tensor:
    h, w = x.shape[2:]
    top, left = (h - crop) // 2, (w - crop) // 2
    return x[:, :, top:top + crop, left:left + crop]


@torch.inference_mode()
def predict(network: nn.Module, images: np.ndarray, crop: int, mean: Sequence[float], std: Sequence[float],
            batch: int = 256) -> np.ndarray:
    network.eval()
    outputs = []
    for start in range(0, len(images), batch):
        x = to_input(images[start:start + batch], mean, std)
        x = center(x, crop)
        outputs.append(torch.softmax(network(normalize(x, mean, std)), dim=1))
    return torch.cat(outputs).numpy()


def train(images: np.ndarray, labels: np.ndarray, classes: int, widths: Sequence[int], crop: int,
          mean: Sequence[float], std: Sequence[float], epochs: int, validation: tuple[np.ndarray, np.ndarray] | None,
          flips: bool = False, batch: int = 64, rate: float = 3e-3, seed: int = 42) -> SmallCNN:
    torch.manual_seed(seed)
    generator = torch.Generator().manual_seed(seed)
    network = SmallCNN(classes, widths)
    optimizer = torch.optim.AdamW(network.parameters(), lr=rate, weight_decay=1e-4)
    steps = epochs * ((len(images) + batch - 1) // batch)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(optimizer, max_lr=rate, total_steps=steps)
    # Balance classes in the loss so rare part types still matter.
    counts = np.bincount(labels, minlength=classes).astype(np.float64)
    weights = torch.tensor(len(labels) / (classes * np.maximum(counts, 1)), dtype=torch.float32)
    loss_function = nn.CrossEntropyLoss(weight=weights, label_smoothing=.05)
    x_all, y_all = to_input(images, mean, std), torch.from_numpy(labels).long()
    best_state, best_accuracy = None, -1.0
    for epoch in range(epochs):
        network.train()
        started, total = time.perf_counter(), 0.0
        order = torch.randperm(len(images), generator=generator)
        for start in range(0, len(order), batch):
            index = order[start:start + batch]
            x = normalize(augment(x_all[index], crop, generator, flips), mean, std)
            loss = loss_function(network(x), y_all[index])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            scheduler.step()
            total += loss.item() * len(index)
        message = f"epoch {epoch + 1}/{epochs} loss {total / len(images):.4f} ({time.perf_counter() - started:.0f}s)"
        if validation is not None:
            accuracy = float((predict(network, validation[0], crop, mean, std).argmax(1) == validation[1]).mean())
            message += f" validation accuracy {accuracy:.4f}"
            if accuracy >= best_accuracy:
                best_accuracy = accuracy
                best_state = {k: v.clone() for k, v in network.state_dict().items()}
        print(message, flush=True)
    if best_state is not None:
        network.load_state_dict(best_state)
    return network.eval()


def confusion(actual: np.ndarray, predicted: np.ndarray, classes: int) -> list[list[int]]:
    matrix = np.zeros((classes, classes), dtype=int)
    np.add.at(matrix, (actual, predicted), 1)
    return matrix.tolist()
