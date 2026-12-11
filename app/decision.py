"""Use the best measured image detector while retaining separately identified patch maps."""
from pathlib import Path
from typing import Any

from PIL import Image

from app.baseline import Baseline
from app.patchmodel import FeatureExtractor, PatchModel


class LocalizedBaseline(PatchModel):
    def __init__(self, directory: Path, category: str, extractor: FeatureExtractor,
                 baseline: Baseline) -> None:
        super().__init__(directory, category, extractor)
        self.baseline = baseline

    def predict(self, image: Image.Image) -> dict[str, Any]:
        spatial = super().predict(image)
        decision = self.baseline.predict(image)
        spatial.update(anomaly_score=decision["anomaly_score"], threshold=decision["threshold"],
                       anomaly_detected=decision["anomaly_detected"],
                       model_version=decision["model_version"] + "+exp02-map",
                       localization_model_version=self.metadata["model_version"],
                       localization_notice="The image decision uses EXP01 RGB references. This separate EXP02 patch map does not explain or determine that RGB decision; inspect both signals manually.")
        return spatial
