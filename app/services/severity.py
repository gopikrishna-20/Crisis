from __future__ import annotations

import math
from typing import Tuple

from app.config.dedup import EVENT_CONFIG


HIGH_RISK_EFFECTS = {"collapse", "fire", "flood"}
MEDIUM_RISK_EFFECTS = {"smoke", "traffic", "traffic_jam", "crowd_panic"}
LOW_RISK_EFFECTS = {"visibility_loss", "minor_disturbance"}
LEGACY_BASE = {
    "explosion": 40.0,
    "fire": 30.0,
    "collapse": 35.0,
    "accident": 20.0,
    "power_outage": 10.0,
    "flood": 15.0,
    "stampede": 30.0,
    "other": 10.0,
}


class SeverityService:
    def compute_details(
        self,
        incident_type: str,
        affected_count: int,
        report_count: int,
        confidence: float = 1.0,
        secondary_signals: list[str] | None = None,
    ) -> tuple[float, str, float, str]:
        cfg = EVENT_CONFIG.get(incident_type, EVENT_CONFIG["other"])
        event_weight = float(cfg.get("type_importance", 1.0))
        radius_weight = float(cfg.get("max_radius", 400.0)) / 500.0
        effect_weight = self._effect_weight(cfg.get("effects", []))
        report_count_weight = math.log(max(0, report_count) + 1.0)
        impact_type_weight = self._impact_weight(str(cfg.get("impact_type", "localized")))

        severity_score = event_weight + radius_weight + effect_weight + report_count_weight + impact_type_weight

        if secondary_signals and self._has_conflicting_signals(incident_type, secondary_signals):
            severity_score *= 0.9

        if confidence < 0.5:
            severity_score *= 0.8
        elif confidence < 0.7:
            severity_score *= 0.9

        severity_label = self._label_for_config_score(severity_score, report_count)
        base = LEGACY_BASE.get(incident_type, LEGACY_BASE["other"])
        report_factor = min(max(1, report_count), 5) * 5
        legacy_score = round(base + (max(0, affected_count) * 2) + report_factor, 2)
        legacy_label = self.label_for_score(legacy_score, report_count)
        return legacy_score, legacy_label, round(severity_score, 3), severity_label

    def compute(
        self,
        incident_type: str,
        affected_count: int,
        report_count: int,
        confidence: float = 1.0,
        secondary_signals: list[str] | None = None,
    ) -> Tuple[float, str]:
        legacy_score, legacy_label, _severity_score, _severity_label = self.compute_details(
            incident_type=incident_type,
            affected_count=affected_count,
            report_count=report_count,
            confidence=confidence,
            secondary_signals=secondary_signals,
        )
        return legacy_score, legacy_label

    @staticmethod
    def label_for_score(score: float, report_count: int, config_label: str | None = None) -> str:
        if config_label == "CRITICAL":
            return "HIGH"
        if config_label == "HIGH":
            return "HIGH" if report_count >= 2 else "MEDIUM"
        if config_label == "MEDIUM":
            return "MEDIUM"
        if config_label == "LOW":
            return "LOW"
        if report_count <= 1:
            return "LOW"
        if report_count >= 4:
            return "HIGH"
        if report_count >= 2:
            return "MEDIUM"
        if score >= 41:
            return "HIGH"
        if score >= 21:
            return "MEDIUM"
        return "LOW"

    @staticmethod
    def _label_for_config_score(score: float, report_count: int) -> str:
        if score >= 10.0:
            label = "CRITICAL"
        elif score >= 7.0:
            label = "HIGH"
        elif score >= 4.0:
            label = "MEDIUM"
        else:
            label = "LOW"

        if report_count == 1 and label in {"HIGH", "CRITICAL"}:
            return "MEDIUM"
        return label

    @staticmethod
    def _effect_weight(effects: list[str]) -> float:
        if not effects:
            return 0.5
        total = 0.0
        for effect in effects:
            token = str(effect).strip().lower().replace(" ", "_")
            if token in HIGH_RISK_EFFECTS:
                total += 2.0
            elif token in MEDIUM_RISK_EFFECTS:
                total += 1.0
            elif token in LOW_RISK_EFFECTS:
                total += 0.5
            else:
                total += 0.5
        return min(total, 4.0)

    @staticmethod
    def _impact_weight(impact_type: str) -> float:
        return {
            "localized": 2.0,
            "propagating": 3.0,
            "area_effect": 1.0,
        }.get(impact_type, 2.0)

    @staticmethod
    def _has_conflicting_signals(incident_type: str, secondary_signals: list[str]) -> bool:
        conflict_pairs = {
            ("accident", "flood"),
            ("flood", "accident"),
            ("power_outage", "stampede"),
            ("stampede", "power_outage"),
        }
        primary = incident_type.strip().lower()
        return any((primary, signal.strip().lower()) in conflict_pairs for signal in secondary_signals)
