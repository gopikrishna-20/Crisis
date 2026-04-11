from __future__ import annotations

import math
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from app.config.dedup import DEDUP_SETTINGS, EVENT_CONFIG
from app.config.scoring_config import SCORING_CONFIG
from app.storage.models import IncidentRecord
from app.utils import scoring as score_util


@dataclass
class DedupDecision:
    action: str
    incident: Optional[IncidentRecord]
    explanation: str
    similarity: float = 0.0
    trace: list[dict] | None = None
    total_score: float = 0.0
    score_breakdown: dict[str, float] | None = None
    agreement_score: float = 0.0
    causal_score: float = 0.0
    evidence_strength: float = 0.0
    diversity_score: float = 0.0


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
        incoming_primary_signal = incident_type
        incoming_secondary_signals = set(secondary_signals or [])
        incoming_effects = self._extract_effects(
            event_type=incident_type,
            report_text=report_text,
            secondary_signals=secondary_signals,
            context=(incoming_source, incoming_visual_labels or []),
        )
        incoming_objects = self._extract_objects(
            report_text=report_text,
            visual_labels=incoming_visual_labels or [],
        )
        incoming_event_cfg = self._event_cfg(incident_type)
        time_window = DEDUP_SETTINGS["time_window"]
        max_search_radius = float(DEDUP_SETTINGS["max_candidate_search_radius"])
        wmap = SCORING_CONFIG["weights"]
        th_high = float(SCORING_CONFIG["merge_threshold_high"])
        th_unc = float(SCORING_CONFIG["merge_threshold_uncertain"])

        best_match: Optional[IncidentRecord] = None
        best_total_score = -1.0
        best_merge_label = "rejected"
        best_breakdown: dict[str, float] = {}
        best_agreement = 0.0
        best_causal = 0.0
        best_evidence = 0.0
        best_diversity = 0.0
        best_similarity = 0.0
        best_distance = float("inf")
        best_time_delta_minutes = 0.0
        best_reasons: list[str] = []
        reasons: list[str] = []
        trace: list[dict] = []

        for incident in incidents:
            distance = haversine_meters(lat, lon, incident.lat, incident.lon)
            time_delta = abs(timestamp - incident.last_seen)
            time_delta_minutes = time_delta.total_seconds() / 60.0

            candidate_cfg = self._event_cfg(incident.type)
            dynamic_radius = min(
                max_search_radius,
                max(float(incoming_event_cfg["max_radius"]), float(candidate_cfg["max_radius"])),
            )
            distance_ok = distance <= dynamic_radius
            time_ok = time_delta <= time_window

            incident_embedding = incident_embeddings.get(incident.id)
            similarity = self._cosine_similarity(embedding, incident_embedding)
            self._logger.info(
                "Computed similarity between report and incident %s: %.4f",
                incident.id,
                similarity,
            )
            if incident.type == incident_type and distance_ok and time_ok and similarity == 0.0:
                self._logger.warning(
                    "WARNING: semantic similarity unexpectedly zero for matching types (incident %s)",
                    incident.id,
                )

            if not distance_ok or not time_ok:
                trace_item = {
                    "report_text": report_text,
                    "candidate_incident_id": incident.id,
                    "distance": round(distance, 2),
                    "distance_meters": round(distance, 2),
                    "time_diff": round(time_delta_minutes, 2),
                    "time_difference_minutes": round(time_delta_minutes, 2),
                    "signal_overlap": 0.0,
                    "effect_overlap": 0.0,
                    "evolution_match": False,
                    "object_match": False,
                    "semantic_similarity": round(similarity, 4),
                    "merge_score": 0.0,
                    "decision": "rejected",
                    "reason": [
                        f"outside spatial/temporal window (distance <= {dynamic_radius:.1f}m and time <= {time_window})"
                    ],
                }
                trace.append(trace_item)
                reasons.append(
                    f"Rejected incident {incident.id}: distance {distance:.1f}m/{dynamic_radius:.1f}m, "
                    f"time gap {time_delta_minutes:.1f}min/{time_window}"
                )
                continue

            candidate_primary = incident.type
            candidate_secondary = set(incident.secondary_signals or [])
            signal_overlap_items = sorted(
                {incoming_primary_signal}
                .union(incoming_secondary_signals)
                .intersection({candidate_primary}.union(candidate_secondary))
            )
            signal_overlap_score = self._overlap_score(
                {incoming_primary_signal}.union(incoming_secondary_signals),
                {candidate_primary}.union(candidate_secondary),
            )

            candidate_context = (incident_contexts or {}).get(incident.id, {})
            candidate_effects = set(candidate_context.get("effects", []))
            if not candidate_effects:
                candidate_effects = self._extract_effects(
                    event_type=incident.type,
                    report_text=candidate_context.get("latest_text", ""),
                    secondary_signals=list(candidate_secondary),
                    context=("context", []),
                )
            effect_overlap_score = self._overlap_score(incoming_effects, candidate_effects)
            effect_overlap_items = sorted(incoming_effects.intersection(candidate_effects))
            effect_signal_overlap_score = self._overlap_score(incoming_effects, {candidate_primary}.union(candidate_secondary))

            evolution_match = self._is_evolution_linked(incident_type, incident.type)
            evolution_score = 1.0 if evolution_match else 0.0
            causal_match = self._is_causal_match(incident_type, incident.type)

            candidate_objects = set(candidate_context.get("objects", []))
            object_consistency = self._object_consistency(incoming_objects, candidate_objects)
            object_match = object_consistency > 0.4

            sem_raw = max(0.0, float(similarity))
            if sem_raw <= 0.0 and incident.type == incident_type:
                sem_raw = 0.62
            elif sem_raw <= 0.0:
                sem_raw = 0.22
            semantic_s = score_util.semantic_score(sem_raw)
            spatial_s = score_util.spatial_score(distance)
            temporal_s = score_util.temporal_score(time_delta_minutes)

            primary_match = incident.type == incident_type
            agreement_base = (
                0.5 if primary_match else (0.3 if evolution_match else 0.0)
            )
            agreement_s = min(
                1.0,
                agreement_base + 0.5 * signal_overlap_score + (0.15 if primary_match else 0.0),
            )
            causal_s = 1.0 if (evolution_match or causal_match) else 0.12
            evidence_s = min(
                1.0,
                0.45 * effect_overlap_score
                + 0.35 * signal_overlap_score
                + 0.2 * effect_signal_overlap_score,
            )
            sources_list = list((incident_contexts or {}).get(incident.id, {}).get("sources", [])) + [incoming_source]
            diversity_s = min(1.0, len(set(sources_list)) / 3.0)

            total_score = (
                float(wmap["semantic"]) * semantic_s
                + float(wmap["spatial"]) * spatial_s
                + float(wmap["temporal"]) * temporal_s
                + float(wmap["agreement"]) * agreement_s
                + float(wmap["causal"]) * causal_s
                + float(wmap["evidence"]) * evidence_s
                + float(wmap["diversity"]) * diversity_s
            )

            strictness = self._merge_strictness(incident_type, incident.type)
            hard_reject = (not causal_match) and signal_overlap_score < 0.2 and object_consistency <= 0.2
            if hard_reject or total_score < th_unc:
                merge_label = "rejected"
            elif total_score >= th_high:
                merge_label = "merged"
            else:
                merge_label = "uncertain"

            decision = "candidate" if merge_label in ("merged", "uncertain") else "rejected"
            candidate_reasons = self._build_reasoning(
                distance=distance,
                time_delta_minutes=time_delta_minutes,
                signal_overlap_items=signal_overlap_items,
                effect_overlap_items=effect_overlap_items,
                evolution_match=evolution_match,
                incoming_type=incident_type,
                candidate_type=incident.type,
                object_consistency=object_consistency,
                total_score=total_score,
                merge_label=merge_label,
                th_high=th_high,
                th_unc=th_unc,
                causal_match=causal_match,
                strictness=strictness,
                hard_reject=hard_reject,
            )
            trace_item = {
                "report_text": report_text,
                "candidate_incident_id": incident.id,
                "distance": round(distance, 2),
                "distance_meters": round(distance, 2),
                "time_diff": round(time_delta_minutes, 2),
                "time_difference_minutes": round(time_delta_minutes, 2),
                "primary_type_incoming": incident_type,
                "primary_type_candidate": incident.type,
                "primary_type_match": incident.type == incident_type,
                "secondary_overlap": sorted(incoming_secondary_signals.intersection(candidate_secondary)),
                "semantic_similarity": round(similarity, 4),
                "signal_overlap": round(signal_overlap_score, 4),
                "effect_overlap": round(effect_overlap_score, 4),
                "effect_signal_overlap": round(effect_signal_overlap_score, 4),
                "spatial_score": round(spatial_s, 4),
                "temporal_score": round(temporal_s, 4),
                "embedding_similarity": round(max(0.0, similarity), 4),
                "object_consistency": round(object_consistency, 4),
                "evolution_score": round(evolution_score, 4),
                "evolution_match": evolution_match,
                "causal_match": causal_match,
                "object_match": object_match,
                "impact_type": str(incoming_event_cfg.get("impact_type", "localized")),
                "strictness_level": strictness,
                "merge_score": round(total_score, 4),
                "total_score": round(total_score, 4),
                "score_breakdown": {
                    "semantic": round(semantic_s, 4),
                    "spatial": round(spatial_s, 4),
                    "temporal": round(temporal_s, 4),
                    "agreement": round(agreement_s, 4),
                    "causal": round(causal_s, 4),
                    "evidence": round(evidence_s, 4),
                    "diversity": round(diversity_s, 4),
                    "final": round(total_score, 4),
                },
                "merge_decision_tier": merge_label,
                "decision": (
                    "merge"
                    if merge_label == "merged"
                    else ("uncertain" if merge_label == "uncertain" else "new")
                ),
                "reason": candidate_reasons,
                "reasoning_steps": candidate_reasons,
            }
            trace.append(trace_item)
            self._logger.info("dedup_compare %s", trace_item)

            if decision != "candidate":
                reasons.append(f"Rejected incident {incident.id}: {'; '.join(candidate_reasons)}")
                continue

            if total_score > best_total_score or (
                math.isclose(total_score, best_total_score) and distance < best_distance
            ):
                best_total_score = total_score
                best_merge_label = merge_label
                best_breakdown = {
                    "semantic": semantic_s,
                    "spatial": spatial_s,
                    "temporal": temporal_s,
                    "agreement": agreement_s,
                    "causal": causal_s,
                    "evidence": evidence_s,
                    "diversity": diversity_s,
                    "final": total_score,
                }
                best_agreement = agreement_s
                best_causal = causal_s
                best_evidence = evidence_s
                best_diversity = diversity_s
                best_distance = distance
                best_similarity = similarity
                best_time_delta_minutes = time_delta_minutes
                best_reasons = candidate_reasons
                best_match = incident

        if best_match is None:
            details = " | ".join(reasons) if reasons else "no existing incidents to compare"
            self._logger.info("dedup_new no_match details=%s", details)
            return DedupDecision(
                action="new",
                incident=None,
                explanation=f"New incident created: no candidate passed multi-stage fusion checks ({details}).",
                trace=trace,
                total_score=0.0,
                score_breakdown={},
                agreement_score=0.0,
                causal_score=0.0,
                evidence_strength=0.0,
                diversity_score=0.0,
            )

        candidate_sources = (
            (incident_contexts or {}).get(best_match.id, {}).get("sources", []) if best_match is not None else []
        )
        is_multimodal = "image" in candidate_sources or incoming_source == "image"
        reason_text = ", ".join(best_reasons) if best_reasons else "score-based fusion"
        tier_note = (
            "high-confidence merge"
            if best_merge_label == "merged"
            else "uncertain merge (mid-band score; monitor for corroboration)"
        )
        self._logger.info(
            "dedup_match incident=%s tier=%s total_score=%.4f breakdown=%s",
            best_match.id,
            best_merge_label,
            best_total_score,
            best_breakdown,
        )

        visual_note = ""
        if incoming_source == "image" and incoming_visual_labels:
            label, confidence = incoming_visual_labels[0]
            visual_note = f" visual labels: {label} ({confidence:.2f})."

        action_out = "merged" if best_merge_label == "merged" else "uncertain"
        return DedupDecision(
            action=action_out,
            incident=best_match,
            explanation=(
                f"Merged into incident {best_match.id} ({tier_note}): normalized type {incident_type} vs {best_match.type}, "
                f"distance {best_distance:.1f}m, time difference {best_time_delta_minutes:.1f}min, "
                f"semantic similarity {best_similarity:.2f}, total_score {best_total_score:.3f}, reasoning {reason_text}.{visual_note}"
            ),
            similarity=best_similarity,
            trace=trace,
            total_score=best_total_score,
            score_breakdown=best_breakdown,
            agreement_score=best_agreement,
            causal_score=best_causal,
            evidence_strength=best_evidence,
            diversity_score=best_diversity,
        )

    @staticmethod
    def _event_cfg(event_type: str) -> dict:
        return EVENT_CONFIG.get(event_type, EVENT_CONFIG["other"])

    @staticmethod
    def _overlap_score(a: set[str], b: set[str]) -> float:
        if not a and not b:
            return 0.0
        union = a.union(b)
        if not union:
            return 0.0
        return len(a.intersection(b)) / len(union)

    @staticmethod
    def _merge_strictness(incoming_type: str, candidate_type: str) -> str:
        incoming = EVENT_CONFIG.get(incoming_type, EVENT_CONFIG["other"]).get("merge_strictness", "medium")
        candidate = EVENT_CONFIG.get(candidate_type, EVENT_CONFIG["other"]).get("merge_strictness", "medium")
        order = {"low": 0, "medium": 1, "high": 2}
        incoming_val = order.get(str(incoming), 1)
        candidate_val = order.get(str(candidate), 1)
        final_val = max(incoming_val, candidate_val)
        for key, value in order.items():
            if value == final_val:
                return key
        return "medium"

    @staticmethod
    def _is_evolution_linked(new_event: str, existing_event: str) -> bool:
        new_cfg = EVENT_CONFIG.get(new_event, EVENT_CONFIG["other"])
        existing_cfg = EVENT_CONFIG.get(existing_event, EVENT_CONFIG["other"])
        return (
            new_event == existing_event
            or new_event in set(existing_cfg.get("evolves_to", []))
            or existing_event in set(new_cfg.get("evolves_to", []))
            or new_event in set(existing_cfg.get("can_be_caused_by", []))
            or existing_event in set(new_cfg.get("can_be_caused_by", []))
        )

    @staticmethod
    def _is_causal_match(new_event: str, existing_event: str) -> bool:
        new_cfg = EVENT_CONFIG.get(new_event, EVENT_CONFIG["other"])
        existing_cfg = EVENT_CONFIG.get(existing_event, EVENT_CONFIG["other"])
        return (
            new_event == existing_event
            or new_event in set(existing_cfg.get("evolves_to", []))
            or existing_event in set(new_cfg.get("can_be_caused_by", []))
        )

    @staticmethod
    def _extract_effects(
        event_type: str,
        report_text: str,
        secondary_signals: list[str],
        context: tuple[str, list[tuple[str, float]]],
    ) -> set[str]:
        lower_text = report_text.casefold()
        source, visual_labels = context
        configured_effects = set(EVENT_CONFIG.get(event_type, EVENT_CONFIG["other"]).get("effects", []))
        extracted = {effect for effect in configured_effects if effect.replace("_", " ") in lower_text}
        extracted.update(secondary_signals or [])
        if source in {"image", "video"}:
            for label, _score in visual_labels:
                label_norm = label.casefold().replace(" ", "_")
                if label_norm in configured_effects:
                    extracted.add(label_norm)
        return extracted

    @staticmethod
    def _extract_objects(report_text: str, visual_labels: list[tuple[str, float]]) -> set[str]:
        object_terms = {
            "vehicle",
            "building",
            "road",
            "bridge",
            "factory",
            "market",
            "train",
            "bus",
            "truck",
            "car",
            "house",
            "crowd",
        }
        text = report_text.casefold()
        extracted = {term for term in object_terms if term in text}
        for label, _score in visual_labels:
            label_norm = label.casefold()
            for term in object_terms:
                if term in label_norm:
                    extracted.add(term)
        return extracted

    @staticmethod
    def _object_consistency(incoming_objects: set[str], candidate_objects: set[str]) -> float:
        if not incoming_objects and not candidate_objects:
            return 0.5
        if not incoming_objects or not candidate_objects:
            return 0.3
        overlap = incoming_objects.intersection(candidate_objects)
        if overlap:
            return min(1.0, 0.6 + (0.2 * len(overlap)))
        return 0.1

    @staticmethod
    def _build_reasoning(
        distance: float,
        time_delta_minutes: float,
        signal_overlap_items: list[str],
        effect_overlap_items: list[str],
        evolution_match: bool,
        incoming_type: str,
        candidate_type: str,
        object_consistency: float,
        total_score: float,
        merge_label: str,
        th_high: float,
        th_unc: float,
        causal_match: bool,
        strictness: str,
        hard_reject: bool,
    ) -> list[str]:
        reasons: list[str] = []
        reasons.append(f"within {distance:.1f}m")
        reasons.append(f"time gap {time_delta_minutes:.1f} minutes")
        if signal_overlap_items:
            reasons.append(f"shared signals: {', '.join(signal_overlap_items)}")
        if effect_overlap_items:
            reasons.append(f"shared effects: {', '.join(effect_overlap_items)}")
        if evolution_match:
            reasons.append(f"{incoming_type} <-> {candidate_type} evolution/causal link")
        if causal_match:
            reasons.append("causal relation validated")
        else:
            reasons.append("causal relation not direct")
        if object_consistency >= 0.6:
            reasons.append("object context aligned")
        elif object_consistency <= 0.2:
            reasons.append("object context conflict")
        reasons.append(f"strictness level: {strictness}")
        if hard_reject:
            reasons.append("rejected by causal+signal guard")
        reasons.append(f"total_score {total_score:.3f} (merged>={th_high:.2f}, uncertain>={th_unc:.2f}) -> {merge_label}")
        return reasons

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
 