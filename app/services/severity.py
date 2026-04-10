from __future__ import annotations

from typing import Dict, Tuple


BASE_SCORE: Dict[str, float] = {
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
    def compute(self, incident_type: str, affected_count: int, report_count: int) -> Tuple[float, str]:
        base = BASE_SCORE.get(incident_type, BASE_SCORE["other"])
        report_factor = min(max(1, report_count), 5) * 5
        score = base + (max(0, affected_count) * 2) + report_factor
        return score, self.label_for_score(score, report_count)

    @staticmethod
    def label_for_score(score: float, report_count: int) -> str:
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
