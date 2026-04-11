from __future__ import annotations

from app.config.scoring_config import SCORING_CONFIG


def _cfg() -> dict[str, object]:
    return SCORING_CONFIG


def spatial_score(distance_m: float) -> float:
    scale = float(_cfg()["distance_scale_m"])
    if scale <= 0:
        return 0.0
    return max(0.0, 1.0 - float(distance_m) / scale)


def temporal_score(time_diff_minutes: float) -> float:
    scale = float(_cfg()["time_scale_min"])
    if scale <= 0:
        return 0.0
    return max(0.0, 1.0 - float(time_diff_minutes) / scale)


def semantic_score(similarity: float) -> float:
    return max(0.0, min(1.0, float(similarity)))
