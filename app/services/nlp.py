from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional
import math
import logging


TYPE_MAP: Dict[str, str] = {
    "fire": "fire",
    "blaze": "fire",
    "burning": "fire",
    "smoke": "fire",
    "explosion": "explosion",
    "blast": "explosion",
    "detonation": "explosion",
    "collapse": "collapse",
    "cave in": "collapse",
    "structural failure": "collapse",
    "crash": "accident",
    "crashed": "accident",
    "collision": "accident",
    "accident": "accident",
    "pileup": "accident",
    "mishap": "accident",
    "skid": "accident",
    "power outage": "power_outage",
    "outage": "power_outage",
    "blackout": "power_outage",
    "power cut": "power_outage",
    "electricity failure": "power_outage",
    "no power supply": "power_outage",
    "flood": "flood",
    "flooding": "flood",
    "waterlogging": "flood",
    "submerged": "flood",
    "stampede": "stampede",
    "crowd crush": "stampede",
    "crowd chaos": "stampede",
    "crowd surge": "stampede",
    "train derailment": "accident",
    "train accident": "accident",
    "railway mishap": "accident",
    "derailed": "accident",
    "bridge collapse": "collapse",
    "bridge failure": "collapse",
    "collapse reported": "collapse",
    "flyover collapsed": "collapse",
    "collapsed": "collapse",
    "fell down": "collapse",
    "structure collapse": "collapse",
    "building collapse": "collapse",
    "flames": "fire",
    "gas leak": "explosion",
    "gas leakage": "explosion",
    "gas smell": "explosion",
    "smell of gas": "explosion",
}

PRIMARY_PRIORITY = ["explosion", "collapse", "fire", "accident", "flood", "stampede", "power_outage"]

QUANTIFIER_MAP = {
    "several": 3,
    "many": 6,
    "multiple": 3,
    "dozens": 24,
    "scores": 40,
    "hundreds": 100,
}


@dataclass
class TypeSignals:
    primary_type: str
    secondary_signals: List[str]


class NLPService:
    def __init__(self) -> None:
        self._embedding_model = None
        self._embedding_load_attempted = False
        self._logger = logging.getLogger("incident_nlp")

    def normalize_text(self, text: str) -> str:
        cleaned = text.casefold()
        cleaned = re.sub(r"[^\w\s]", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def detect_type_signals(self, normalized_text: str) -> TypeSignals:
        found: List[str] = []
        for token, canonical in TYPE_MAP.items():
            if re.search(rf"\b{re.escape(token)}\b", normalized_text):
                found.append(canonical)

        unique_signals = list(dict.fromkeys(found))
        if not unique_signals:
            return TypeSignals(primary_type="other", secondary_signals=[])

        primary = self._choose_primary(unique_signals)
        secondary = [signal for signal in unique_signals if signal != primary]
        return TypeSignals(primary_type=primary, secondary_signals=secondary)

    def detect_incident_type(self, normalized_text: str) -> str:
        # Backward-compatible helper retained for existing callers.
        return self.detect_type_signals(normalized_text).primary_type

    @staticmethod
    def _choose_primary(signals: List[str]) -> str:
        for preferred in PRIMARY_PRIORITY:
            if preferred in signals:
                return preferred
        return signals[0]

    def extract_affected_count(self, normalized_text: str) -> int:
        explicit_match = re.search(
            r"\b(\d+)\s+(injured|dead|killed|missing|trapped|affected|wounded|evacuated)\b",
            normalized_text,
        )
        if explicit_match:
            return int(explicit_match.group(1))

        for quantifier, value in QUANTIFIER_MAP.items():
            if re.search(rf"\b{quantifier}\b", normalized_text):
                return value
        return 1

    def generate_embedding(self, normalized_text: str) -> Optional[List[float]]:
        # Keep endpoint functional even if sentence-transformers/model is unavailable.
        if not normalized_text or not normalized_text.strip():
            self._logger.warning("generate_embedding called with empty text")
            return None

        if not self._embedding_load_attempted:
            self._embedding_load_attempted = True
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore

                self._embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
                self._logger.info("Loaded sentence-transformer model all-MiniLM-L6-v2")
            except Exception:
                self._embedding_model = None
                self._logger.exception("Failed to load sentence-transformer model")

        if self._embedding_model is None:
            self._logger.warning("Embedding model unavailable; returning None")
            return None

        vector = self._embedding_model.encode(normalized_text, normalize_embeddings=False)
        raw = vector.tolist() if hasattr(vector, "tolist") else list(vector)
        if not raw:
            self._logger.warning("Embedding vector empty for input: %s", normalized_text)
            return None
        norm = math.sqrt(sum(v * v for v in raw))
        if norm == 0.0:
            self._logger.warning("Embedding norm is zero for input: %s", normalized_text)
            return None
        normalized = [v / norm for v in raw]
        self._logger.info(
            "Generated embedding with norm %.6f length=%d first5=%s",
            math.sqrt(sum(v * v for v in normalized)),
            len(normalized),
            [round(v, 6) for v in normalized[:5]],
        )
        return normalized

    def embedding_debug_stats(self, text: str) -> dict:
        normalized = self.normalize_text(text)
        emb = self.generate_embedding(normalized)
        if emb is None:
            return {
                "input_text": text,
                "normalized_text": normalized,
                "embedding_available": False,
            }
        norm = math.sqrt(sum(v * v for v in emb))
        return {
            "input_text": text,
            "normalized_text": normalized,
            "embedding_available": True,
            "embedding_length": len(emb),
            "first5": [round(v, 6) for v in emb[:5]],
            "norm": round(norm, 6),
        }
