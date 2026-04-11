from __future__ import annotations

SCORING_CONFIG: dict[str, object] = {
    "distance_scale_m": 500,
    # Softer than wall-clock dedup gates: within-window reports should keep a usable temporal score.
    "time_scale_min": 60,
    "merge_threshold_high": 0.7,
    "merge_threshold_uncertain": 0.5,
    "weights": {
        "semantic": 0.25,
        "spatial": 0.15,
        "temporal": 0.10,
        "agreement": 0.15,
        "causal": 0.15,
        "evidence": 0.15,
        "diversity": 0.05,
    },
    "confidence_weights": {
        "evidence": 0.25,
        "semantic": 0.20,
        "spatial": 0.15,
        "temporal": 0.10,
        "agreement": 0.15,
        "causal": 0.10,
        "diversity": 0.05,
    },
}
