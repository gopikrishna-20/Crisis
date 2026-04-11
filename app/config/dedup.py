from __future__ import annotations

import os
from datetime import timedelta


def _get_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


EVENT_CONFIG: dict[str, dict] = {
    "fire": {
        "evolves_to": ["smoke", "explosion", "collapse"],
        "can_be_caused_by": ["explosion", "power_outage", "accident"],
        "base_radius": 150.0,
        "max_radius": 700.0,
        "effects": ["smoke", "heat", "visibility_loss", "burning", "toxic_fumes"],
        "merge_strictness": "medium",
        "impact_type": "propagating",
        "type_importance": 3.0,
    },
    "explosion": {
        "evolves_to": ["fire", "smoke", "collapse"],
        "can_be_caused_by": ["gas_leak", "fire", "accident"],
        "base_radius": 250.0,
        "max_radius": 1000.0,
        "effects": ["blast_wave", "debris", "smoke", "shock", "fire"],
        "merge_strictness": "high",
        "impact_type": "localized",
        "type_importance": 3.0,
    },
    "collapse": {
        "evolves_to": ["dust_cloud", "accident"],
        "can_be_caused_by": ["explosion", "flood", "fire", "accident"],
        "base_radius": 180.0,
        "max_radius": 850.0,
        "effects": ["debris", "trapped_people", "road_blocked", "dust_cloud"],
        "merge_strictness": "high",
        "impact_type": "localized",
        "type_importance": 3.0,
    },
    "accident": {
        "evolves_to": ["fire", "explosion", "traffic_jam"],
        "can_be_caused_by": ["flood", "power_outage", "smoke"],
        "base_radius": 120.0,
        "max_radius": 500.0,
        "effects": ["injury", "road_blocked", "vehicle_damage", "traffic_jam"],
        "merge_strictness": "medium",
        "impact_type": "localized",
        "type_importance": 2.0,
    },
    "flood": {
        "evolves_to": ["accident", "power_outage", "landslide"],
        "can_be_caused_by": ["rainfall", "dam_failure"],
        "base_radius": 300.0,
        "max_radius": 1500.0,
        "effects": ["waterlogging", "road_blocked", "evacuation", "submerged"],
        "merge_strictness": "low",
        "impact_type": "area_effect",
        "type_importance": 3.0,
    },
    "stampede": {
        "evolves_to": ["accident"],
        "can_be_caused_by": ["panic", "explosion", "fire"],
        "base_radius": 100.0,
        "max_radius": 350.0,
        "effects": ["injury", "crowd_crush", "panic", "evacuation"],
        "merge_strictness": "high",
        "impact_type": "propagating",
        "type_importance": 2.0,
    },
    "power_outage": {
        "evolves_to": ["fire", "accident"],
        "can_be_caused_by": ["flood", "storm", "grid_failure", "explosion"],
        "base_radius": 500.0,
        "max_radius": 3000.0,
        "effects": ["darkness", "signal_failure", "service_disruption"],
        "merge_strictness": "low",
        "impact_type": "area_effect",
        "type_importance": 1.0,
    },
    "vehicle_fire": {
        "evolves_to": ["fire", "smoke"],
        "can_be_caused_by": ["accident", "explosion"],
        "base_radius": 120.0,
        "max_radius": 450.0,
        "effects": ["fire", "smoke", "traffic_jam"],
        "merge_strictness": "medium",
        "impact_type": "localized",
        "type_importance": 2.5,
    },
    "smoke": {
        "evolves_to": ["visibility_loss"],
        "can_be_caused_by": ["fire", "explosion", "vehicle_fire"],
        "base_radius": 220.0,
        "max_radius": 900.0,
        "effects": ["visibility_loss"],
        "merge_strictness": "low",
        "impact_type": "area_effect",
        "type_importance": 1.0,
    },
    "other": {
        "evolves_to": [],
        "can_be_caused_by": [],
        "base_radius": 120.0,
        "max_radius": 400.0,
        "effects": [],
        "merge_strictness": "medium",
        "impact_type": "localized",
        "type_importance": 1.0,
    },
}


DEDUP_SETTINGS: dict[str, object] = {
    "time_window": timedelta(minutes=_get_int("DEDUP_TIME_WINDOW_MINUTES", 15)),
    "max_candidate_search_radius": _get_float("DEDUP_MAX_CANDIDATE_RADIUS_METERS", 1200.0),
    "merge_thresholds": {
        "low": _get_float("DEDUP_THRESHOLD_LOW", 0.5),
        "medium": _get_float("DEDUP_THRESHOLD_MEDIUM", 0.55),
        "high": _get_float("DEDUP_THRESHOLD_HIGH", 0.6),
    },
    "weights": {
        "spatial_score": _get_float("DEDUP_W_SPATIAL", 0.18),
        "temporal_score": _get_float("DEDUP_W_TEMPORAL", 0.14),
        "signal_overlap": _get_float("DEDUP_W_SIGNAL", 0.2),
        "effect_overlap": _get_float("DEDUP_W_EFFECT", 0.1),
        "evolution_score": _get_float("DEDUP_W_EVOLUTION", 0.12),
        "object_consistency": _get_float("DEDUP_W_OBJECT", 0.08),
        "embedding_similarity": _get_float("DEDUP_W_EMBEDDING", 0.18),
    },
}
