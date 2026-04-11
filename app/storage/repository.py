from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Dict, List, Optional

from app.config.dedup import EVENT_CONFIG
from app.storage.models import IncidentRecord, ReportRecord, SeverityRecord


class InMemoryRepository:
    def __init__(self) -> None:
        self._next_incident_id = 1
        self._next_report_id = 1
        self._incidents: Dict[int, IncidentRecord] = {}
        self._reports: Dict[int, ReportRecord] = {}
        self._dedup_traces: List[dict] = []

    def new_incident_id(self) -> int:
        current = self._next_incident_id
        self._next_incident_id += 1
        return current

    def new_report_id(self) -> int:
        current = self._next_report_id
        self._next_report_id += 1
        return current

    def add_incident(self, incident: IncidentRecord) -> IncidentRecord:
        self._incidents[incident.id] = incident
        return incident

    def get_incident(self, incident_id: int) -> Optional[IncidentRecord]:
        return self._incidents.get(incident_id)

    def list_incidents(self) -> List[IncidentRecord]:
        return list(self._incidents.values())

    def add_report(self, report: ReportRecord) -> ReportRecord:
        self._reports[report.id] = report
        return report

    def get_report(self, report_id: int) -> Optional[ReportRecord]:
        return self._reports.get(report_id)

    def list_reports_for_incident(self, incident_id: int) -> List[ReportRecord]:
        return [report for report in self._reports.values() if report.incident_id == incident_id]

    def update_incident(self, incident: IncidentRecord) -> IncidentRecord:
        self._incidents[incident.id] = incident
        return incident

    def add_dedup_trace(self, trace: dict) -> None:
        self._dedup_traces.append(trace)
        if len(self._dedup_traces) > 200:
            self._dedup_traces = self._dedup_traces[-200:]

    def list_dedup_traces(self) -> List[dict]:
        return list(self._dedup_traces)

    def recompute_incident_centroid(self, incident: IncidentRecord, report: ReportRecord) -> IncidentRecord:
        report_count_before = len(incident.report_ids)
        if report_count_before == 0:
            incident.lat = report.lat
            incident.lon = report.lon
            return incident

        event_cfg = EVENT_CONFIG.get(incident.type, EVENT_CONFIG["other"])
        impact_type = str(event_cfg.get("impact_type", "localized"))
        impact_weights = {
            "localized": 3.0,
            "propagating": 2.0,
            "area_effect": 1.0,
        }
        new_weight = impact_weights.get(impact_type, 2.0)
        existing_weight = float(report_count_before)

        incident.lat = ((incident.lat * existing_weight) + (report.lat * new_weight)) / (existing_weight + new_weight)
        incident.lon = ((incident.lon * existing_weight) + (report.lon * new_weight)) / (existing_weight + new_weight)
        return incident

    @staticmethod
    def incident_to_dict(incident: IncidentRecord) -> dict:
        data = asdict(incident)
        data["first_seen"] = incident.first_seen.isoformat()
        data["last_seen"] = incident.last_seen.isoformat()
        return data

    @staticmethod
    def report_to_dict(report: ReportRecord) -> dict:
        data = asdict(report)
        data["timestamp"] = report.timestamp.isoformat()
        return data

    @staticmethod
    def apply_incident_severity(
        incident: IncidentRecord,
        score: float,
        label: str,
        severity_score: float | None = None,
        severity_label: str | None = None,
    ) -> IncidentRecord:
        incident.severity = SeverityRecord(
            score=score,
            label=label,
            severity_score=score if severity_score is None else severity_score,
            severity_label=label if severity_label is None else severity_label,
        )
        return incident

    @staticmethod
    def update_incident_timestamps(incident: IncidentRecord, timestamp: datetime) -> IncidentRecord:
        if timestamp < incident.first_seen:
            incident.first_seen = timestamp
        if timestamp > incident.last_seen:
            incident.last_seen = timestamp
        return incident
