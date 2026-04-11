from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from typing import Any, Optional

import redis

from app.storage.models import IncidentRecord, ReportRecord, SeverityRecord


def _dt_iso(d: datetime) -> str:
    return d.isoformat()


def severity_to_dict(s: SeverityRecord) -> dict[str, Any]:
    return {
        "score": s.score,
        "label": s.label,
        "severity_score": s.severity_score,
        "severity_label": s.severity_label,
    }


def severity_from_dict(d: dict[str, Any]) -> SeverityRecord:
    return SeverityRecord(
        score=float(d.get("score", 0.0)),
        label=str(d.get("label", "LOW")),
        severity_score=float(d.get("severity_score", d.get("score", 0.0))),
        severity_label=str(d.get("severity_label", d.get("label", "LOW"))),
    )


def encode_incident_record(inc: IncidentRecord) -> dict[str, Any]:
    d = asdict(inc)
    d["first_seen"] = _dt_iso(inc.first_seen)
    d["last_seen"] = _dt_iso(inc.last_seen)
    d["severity"] = severity_to_dict(inc.severity)
    return d


def decode_incident_record(d: dict[str, Any]) -> IncidentRecord:
    sev = d.get("severity") or {}
    return IncidentRecord(
        id=int(d["id"]),
        type=str(d["type"]),
        lat=float(d["lat"]),
        lon=float(d["lon"]),
        report_ids=list(d.get("report_ids", [])),
        modalities=list(d.get("modalities", [])),
        first_seen=datetime.fromisoformat(str(d["first_seen"]).replace("Z", "+00:00")),
        last_seen=datetime.fromisoformat(str(d["last_seen"]).replace("Z", "+00:00")),
        secondary_signals=list(d.get("secondary_signals", [])),
        affected_count=int(d.get("affected_count", 0)),
        confidence=float(d.get("confidence", 0.0)),
        type_match_count=int(d.get("type_match_count", 0)),
        semantic_similarity_sum=float(d.get("semantic_similarity_sum", 0.0)),
        semantic_similarity_count=int(d.get("semantic_similarity_count", 0)),
        causal_chain=list(d.get("causal_chain", [])),
        secondary_effects=list(d.get("secondary_effects", [])),
        verification_state=str(d.get("verification_state", "UNVERIFIED")),
        severity=severity_from_dict(sev) if isinstance(sev, dict) else SeverityRecord(0.0, "LOW"),
        severity_tier=d.get("severity_tier"),
        severity_reason=d.get("severity_reason"),
        severity_source=d.get("severity_source"),
        confidence_history=list(d.get("confidence_history", [])),
        severity_history=list(d.get("severity_history", [])),
        verification_history=list(d.get("verification_history", [])),
        last_fusion_trace=d.get("last_fusion_trace"),
        last_validation_flags=d.get("last_validation_flags"),
    )


def encode_report_record(rp: ReportRecord) -> dict[str, Any]:
    d = asdict(rp)
    d["timestamp"] = _dt_iso(rp.timestamp)
    return d


def decode_report_record(d: dict[str, Any]) -> ReportRecord:
    return ReportRecord(
        id=int(d["id"]),
        raw_text=str(d["raw_text"]),
        normalized_text=str(d["normalized_text"]),
        incident_type=str(d["incident_type"]),
        primary_type=str(d["primary_type"]),
        affected_count=int(d["affected_count"]),
        lat=float(d["lat"]),
        lon=float(d["lon"]),
        timestamp=datetime.fromisoformat(str(d["timestamp"]).replace("Z", "+00:00")),
        incident_id=int(d["incident_id"]),
        source=str(d.get("source", "text")),
        visual_labels=list(d.get("visual_labels", [])),
        secondary_signals=list(d.get("secondary_signals", [])),
        embedding=d.get("embedding"),
    )


class RedisFusionState:
    """Single-key JSON blob for incidents + reports + traces (worker + API shared)."""

    KEY = "fusion:state"

    def __init__(self, redis_url: str) -> None:
        self._r = redis.from_url(redis_url, decode_responses=True)
        self._lock_key = "fusion:state_lock"

    def _default_state(self) -> dict[str, Any]:
        return {
            "incidents": {},
            "reports": {},
            "dedup_traces": [],
            "next_incident_id": 1,
            "next_report_id": 1,
        }

    def load(self) -> dict[str, Any]:
        raw = self._r.get(self.KEY)
        if not raw:
            return self._default_state()
        data = json.loads(raw)
        if "next_incident_id" not in data:
            data["next_incident_id"] = 1
        if "next_report_id" not in data:
            data["next_report_id"] = 1
        if "dedup_traces" not in data:
            data["dedup_traces"] = []
        return data

    def save(self, state: dict[str, Any]) -> None:
        self._r.set(self.KEY, json.dumps(state, default=str))

    def with_lock(self, fn, max_wait: int = 30) -> Any:
        import time

        deadline = time.time() + max_wait
        while time.time() < deadline:
            if self._r.set(self._lock_key, "1", nx=True, ex=120):
                try:
                    st = self.load()
                    out = fn(st)
                    self.save(st)
                    return out
                finally:
                    self._r.delete(self._lock_key)
            time.sleep(0.05)
        raise RuntimeError("Could not acquire fusion state lock")


class RedisRepository:
    """Drop-in replacement for InMemoryRepository backed by Redis JSON state."""

    def __init__(self, redis_url: str) -> None:
        self._store = RedisFusionState(redis_url)

    def new_incident_id(self) -> int:
        def bump(st: dict[str, Any]) -> int:
            cur = int(st["next_incident_id"])
            st["next_incident_id"] = cur + 1
            return cur

        return self._store.with_lock(lambda st: bump(st))

    def new_report_id(self) -> int:
        def bump(st: dict[str, Any]) -> int:
            cur = int(st["next_report_id"])
            st["next_report_id"] = cur + 1
            return cur

        return self._store.with_lock(lambda st: bump(st))

    def add_incident(self, incident: IncidentRecord) -> IncidentRecord:
        def op(st: dict[str, Any]) -> IncidentRecord:
            st["incidents"][str(incident.id)] = encode_incident_record(incident)
            return incident

        return self._store.with_lock(lambda st: op(st))

    def get_incident(self, incident_id: int) -> Optional[IncidentRecord]:
        st = self._store.load()
        raw = st["incidents"].get(str(incident_id))
        return decode_incident_record(raw) if raw else None

    def list_incidents(self) -> list[IncidentRecord]:
        st = self._store.load()
        return [decode_incident_record(v) for v in st["incidents"].values()]

    def add_report(self, report: ReportRecord) -> ReportRecord:
        def op(st: dict[str, Any]) -> ReportRecord:
            st["reports"][str(report.id)] = encode_report_record(report)
            return report

        return self._store.with_lock(lambda st: op(st))

    def get_report(self, report_id: int) -> Optional[ReportRecord]:
        st = self._store.load()
        raw = st["reports"].get(str(report_id))
        return decode_report_record(raw) if raw else None

    def list_reports_for_incident(self, incident_id: int) -> list[ReportRecord]:
        st = self._store.load()
        out: list[ReportRecord] = []
        for v in st["reports"].values():
            rp = decode_report_record(v)
            if rp.incident_id == incident_id:
                out.append(rp)
        return out

    def update_incident(self, incident: IncidentRecord) -> IncidentRecord:
        def op(st: dict[str, Any]) -> IncidentRecord:
            st["incidents"][str(incident.id)] = encode_incident_record(incident)
            return incident

        return self._store.with_lock(lambda st: op(st))

    def add_dedup_trace(self, trace: dict) -> None:
        def op(st: dict[str, Any]) -> None:
            traces: list = st["dedup_traces"]
            traces.append(trace)
            if len(traces) > 200:
                st["dedup_traces"] = traces[-200:]

        self._store.with_lock(lambda st: op(st))

    def list_dedup_traces(self) -> list[dict]:
        st = self._store.load()
        return list(st.get("dedup_traces", []))

    def recompute_incident_centroid(self, incident: IncidentRecord, report: ReportRecord) -> IncidentRecord:
        from app.config.dedup import EVENT_CONFIG

        iid = incident.id

        def op(st: dict[str, Any]) -> IncidentRecord:
            inc = decode_incident_record(st["incidents"][str(iid)])
            report_count_before = len(inc.report_ids)
            if report_count_before == 0:
                inc.lat = report.lat
                inc.lon = report.lon
            else:
                event_cfg = EVENT_CONFIG.get(inc.type, EVENT_CONFIG["other"])
                impact_type = str(event_cfg.get("impact_type", "localized"))
                impact_weights = {"localized": 3.0, "propagating": 2.0, "area_effect": 1.0}
                new_weight = impact_weights.get(impact_type, 2.0)
                existing_weight = float(report_count_before)
                inc.lat = ((inc.lat * existing_weight) + (report.lat * new_weight)) / (existing_weight + new_weight)
                inc.lon = ((inc.lon * existing_weight) + (report.lon * new_weight)) / (existing_weight + new_weight)
            st["incidents"][str(iid)] = encode_incident_record(inc)
            incident.lat = inc.lat
            incident.lon = inc.lon
            return incident

        return self._store.with_lock(lambda st: op(st))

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

    @staticmethod
    def incident_to_dict(incident: IncidentRecord) -> dict:
        return encode_incident_record(incident)

    @staticmethod
    def report_to_dict(report: ReportRecord) -> dict:
        return encode_report_record(report)


class RedisJobStore:
    """Pending reports + Celery task metadata."""

    def __init__(self, redis_url: str) -> None:
        self._r = redis.from_url(redis_url, decode_responses=True)

    def save_pending(self, report_id: int, payload: dict[str, Any]) -> None:
        self._r.set(f"fusion:pending:{report_id}", json.dumps(payload, default=str))

    def get_pending(self, report_id: int) -> Optional[dict[str, Any]]:
        raw = self._r.get(f"fusion:pending:{report_id}")
        return json.loads(raw) if raw else None

    def delete_pending(self, report_id: int) -> None:
        self._r.delete(f"fusion:pending:{report_id}")

    def save_task_meta(self, task_id: str, meta: dict[str, Any]) -> None:
        self._r.set(f"fusion:task:{task_id}", json.dumps(meta, default=str), ex=86400 * 7)

    def get_task_meta(self, task_id: str) -> Optional[dict[str, Any]]:
        raw = self._r.get(f"fusion:task:{task_id}")
        return json.loads(raw) if raw else None
