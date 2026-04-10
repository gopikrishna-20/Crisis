from __future__ import annotations

import math
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Optional

from app.storage.models import IncidentRecord


DISTANCE_THRESHOLD_METERS = 500.0
TIME_THRESHOLD = timedelta(minutes=10)


@dataclass
class DedupDecision:
    action: str
    incident: Optional[IncidentRecord]
    explanation: str
    similarity: float = 0.0
    trace: list[dict] | None = None


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lon / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


class DedupService:
    def __init__(self) -> None:
        self._logger = logging.getLogger("incident_dedup")

    def find_match(
        self,
        report_text: str,
        incident_type: str,
        secondary_signals: list[str],
        embedding: Optional[list[float]],
        lat: float,
        lon: float,
        timestamp: datetime,
        incidents: Iterable[IncidentRecord],
        incident_embeddings: dict[int, Optional[list[float]]],
        incoming_source: str = "text",
        incoming_visual_labels: Optional[list[tuple[str, float]]] = None,
        incident_contexts: Optional[dict[int, dict]] = None,
    ) -> DedupDecision:
        best_match: Optional[IncidentRecord] = None
        best_distance = float("inf")
        best_similarity = 0.0
        best_time_delta_minutes = 0.0
        best_basis = "primary type match"
        best_secondary_overlap: list[str] = []
        reasons: list[str] = []
        trace: list[dict] = []

        for incident in incidents:
            distance = haversine_meters(lat, lon, incident.lat, incident.lon)
            time_delta = abs(timestamp - incident.last_seen)
            time_delta_minutes = time_delta.total_seconds() / 60.0

            distance_ok = distance <= DISTANCE_THRESHOLD_METERS
            time_ok = time_delta <= TIME_THRESHOLD
            secondary_overlap = sorted(set(secondary_signals).intersection(set(incident.secondary_signals)))
            primary_match = incident.type == incident_type
            type_ok = primary_match or bool(secondary_overlap)

            incident_embedding = incident_embeddings.get(incident.id)
            similarity = self._cosine_similarity(embedding, incident_embedding)
            self._logger.info(
                "Computed similarity between report and incident %s: %.4f",
                incident.id,
                similarity,
            )
            if primary_match and distance_ok and time_ok and similarity == 0.0:
                self._logger.warning(
                    "WARNING: semantic similarity unexpectedly zero for matching types (incident %s)",
                    incident.id,
                )

            semantic_ok = False
            if not type_ok and distance_ok and time_ok:
                semantic_ok = similarity > 0.7

            trace_item = {
                "report_text": report_text,
                "candidate_incident_id": incident.id,
                "distance_meters": round(distance, 2),
                "time_difference_minutes": round(time_delta_minutes, 2),
                "primary_type_incoming": incident_type,
                "primary_type_candidate": incident.type,
                "primary_type_match": primary_match,
                "secondary_overlap": secondary_overlap,
                "semantic_similarity": round(similarity, 4),
                "decision": "candidate" if (distance_ok and time_ok and (type_ok or semantic_ok)) else "rejected",
            }
            trace.append(trace_item)
            self._logger.info("dedup_compare %s", trace_item)

            if not distance_ok or not time_ok or not (type_ok or semantic_ok):
                reasons.append(
                    f"Rejected incident {incident.id}: primary types ({incident_type} vs {incident.type}), "
                    f"distance {distance:.1f}m {'<=' if distance_ok else '>'} {DISTANCE_THRESHOLD_METERS:.0f}m, "
                    f"time gap {time_delta_minutes:.1f}min {'<=' if time_ok else '>'} 10min, "
                    f"secondary overlap {secondary_overlap if secondary_overlap else 'none'}, "
                    f"semantic similarity {similarity:.2f}"
                )
                continue

            if distance < best_distance or (distance == best_distance and similarity > best_similarity):
                best_distance = distance
                best_similarity = similarity
                best_time_delta_minutes = time_delta_minutes
                best_secondary_overlap = secondary_overlap
                if primary_match:
                    best_basis = "primary type match"
                elif secondary_overlap:
                    best_basis = "secondary signal overlap"
                else:
                    best_basis = "semantic fallback"
                best_match = incident

        if best_match is None:
            details = " | ".join(reasons) if reasons else "no existing incidents to compare"
            return DedupDecision(
                action="new",
                incident=None,
                explanation=f"New incident created: no candidate passed type+distance+time checks ({details}).",
                trace=trace,
            )

        candidate_sources = (
            (incident_contexts or {}).get(best_match.id, {}).get("sources", []) if best_match is not None else []
        )
        is_multimodal = "image" in candidate_sources or incoming_source == "image"
        overlap_text = ", ".join(best_secondary_overlap) if best_secondary_overlap else "none"
        if best_basis == "primary type match":
            if is_multimodal:
                reason_text = (
                    "merged due to consistent "
                    f"{incident_type}-related signals from image and text"
                )
            else:
                reason_text = "merged due to primary type match and proximity"
        elif best_basis == "secondary signal overlap":
            reason_text = f"primary types differ, merged due to secondary signal overlap: {overlap_text}"
        else:
            reason_text = f"primary types differ, merged via semantic fallback (similarity {best_similarity:.2f})"

        visual_note = ""
        if incoming_source == "image" and incoming_visual_labels:
            label, confidence = incoming_visual_labels[0]
            visual_note = f" visual labels: {label} ({confidence:.2f})."

        return DedupDecision(
            action="merged",
            incident=best_match,
            explanation=(
                f"Merged into incident {best_match.id}: normalized type {incident_type} vs {best_match.type}, "
                f"distance {best_distance:.1f}m, time difference {best_time_delta_minutes:.1f}min, "
                f"semantic similarity {best_similarity:.2f}, signal overlap {overlap_text}, {reason_text}.{visual_note}"
            ),
            similarity=best_similarity,
            trace=trace,
        )

    @staticmethod
    def _cosine_similarity(vec_a: Optional[list[float]], vec_b: Optional[list[float]]) -> float:
        if not vec_a or not vec_b:
            return 0.0
        length = min(len(vec_a), len(vec_b))
        if length == 0:
            return 0.0
        a = vec_a[:length]
        b = vec_b[:length]
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)
