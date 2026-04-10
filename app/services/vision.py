from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import logging
from typing import Optional

from PIL import Image


VISION_LABELS = [
    "fire",
    "smoke",
    "explosion",
    "blast damage",
    "accident",
    "damaged vehicle",
    "vehicle collision",
    "crowd panic",
]

LABEL_TO_TYPE = {
    "fire": "fire",
    "smoke": "fire",
    "explosion": "explosion",
    "blast damage": "explosion",
    "accident": "accident",
    "damaged vehicle": "accident",
    "vehicle collision": "accident",
    "crowd panic": "stampede",
}

PRIMARY_PRIORITY = ["explosion", "fire", "accident", "stampede"]


@dataclass
class VisionResult:
    top_labels: list[tuple[str, float]]
    primary_type: str
    secondary_signals: list[str]
    summary_text: str


class CLIPVisionService:
    def __init__(self) -> None:
        self._logger = logging.getLogger("incident_vision")
        self._model = None
        self._processor = None
        self._load_attempted = False

    def _load(self) -> None:
        if self._load_attempted:
            return
        self._load_attempted = True
        try:
            from transformers import CLIPModel, CLIPProcessor  # type: ignore

            self._model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
            self._processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
            self._logger.info("Loaded CLIP model openai/clip-vit-base-patch32")
        except Exception:
            self._logger.exception("Failed to load CLIP model")
            self._model = None
            self._processor = None

    def analyze_image_bytes(self, image_bytes: bytes) -> VisionResult:
        self._load()
        if self._model is None or self._processor is None:
            return VisionResult(
                top_labels=[],
                primary_type="other",
                secondary_signals=[],
                summary_text="image content could not be classified",
            )

        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        return self.classify_image(image)

    def classify_image(self, image: Image.Image) -> VisionResult:
        self._load()
        if self._model is None or self._processor is None:
            return VisionResult(
                top_labels=[],
                primary_type="other",
                secondary_signals=[],
                summary_text="image content could not be classified",
            )

        inputs = self._processor(text=VISION_LABELS, images=image, return_tensors="pt", padding=True)
        outputs = self._model(**inputs)
        probs = outputs.logits_per_image.softmax(dim=1)[0]
        scored = [(VISION_LABELS[i], float(probs[i])) for i in range(len(VISION_LABELS))]
        ranked = sorted(scored, key=lambda x: x[1], reverse=True)[:3]

        primary_type, secondary_signals = self._infer_types(ranked)
        summary = self._build_summary(ranked)

        self._logger.info("Detected top-3 labels with confidence: %s", ranked)
        self._logger.info("Chosen primary_type: %s secondary_signals: %s", primary_type, secondary_signals)
        self._logger.info("Generated summary: %s", summary)
        return VisionResult(
            top_labels=ranked,
            primary_type=primary_type,
            secondary_signals=secondary_signals,
            summary_text=summary,
        )

    def _infer_types(self, ranked_labels: list[tuple[str, float]]) -> tuple[str, list[str]]:
        mapped = [LABEL_TO_TYPE[label] for label, _ in ranked_labels if label in LABEL_TO_TYPE]
        unique = list(dict.fromkeys(mapped))
        if not unique:
            return "other", []

        primary = self._choose_primary(unique)
        secondary = [signal for signal in unique if signal != primary]
        return primary, secondary

    @staticmethod
    def _choose_primary(types: list[str]) -> str:
        for preferred in PRIMARY_PRIORITY:
            if preferred in types:
                return preferred
        return types[0]

    @staticmethod
    def _build_summary(ranked_labels: list[tuple[str, float]]) -> str:
        if not ranked_labels:
            return "image content could not be classified"
        label_terms = [label for label, _ in ranked_labels[:2]]
        if len(label_terms) == 1:
            return f"image shows {label_terms[0]} in urban area"
        return f"image shows {label_terms[0]} and {label_terms[1]} in urban area"
