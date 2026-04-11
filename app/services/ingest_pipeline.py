from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Optional

from app.config.dedup import EVENT_CONFIG
from app.config.scoring_config import SCORING_CONFIG
from app.schemas.report import (
    FusionTraceOut,
    ScoreBreakdownOut,
    SeverityOut,
    TextReportOut,
    ValidationFlagsOut,
)
from app.services.incident_consistency import (
    warn_confidence_merge_regression,
    warn_duplicate_confidence_inflation,
    warn_severity_jump,
    warn_verification_regression,
    verification_progression_ok,
)
from app.services.dedup import DedupDecision, DedupService
from app.services.nlp import NLPService
from app.services.severity import SeverityService
from app.services.severity_service import compute_severity
from app.services.verification import derive_verification_state
from app.storage.models import IncidentRecord, ReportRecord

_log = logging.getLogger("incident_ingest")


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _new_report_score_breakdown(
    *,
    embedding: list[float] | None,
    secondary_signals: list[str],
    visual_labels: list[tuple[str, float]] | None,
    source: str,
) -> dict[str, float]:
    emb_boost = 0.35 if embedding and len(embedding) > 0 else 0.0
    sig_boost = min(0.35, len(secondary_signals) * 0.1)
    vis_boost = min(0.3, len(visual_labels or []) * 0.15)
    evidence = _clamp01(emb_boost + sig_boost + vis_boost + 0.15)
    diversity = min(1.0, len({source}) / 3.0)
    return {
        "semantic": 1.0,
        "spatial": 1.0,
        "temporal": 1.0,
        "agreement": 1.0,
        "causal": 1.0,
        "evidence": evidence,
        "diversity": diversity,
        "final": 0.0,
    }


def _resolve_score_breakdown(
    decision: DedupDecision,
    *,
    embedding: list[float] | None,
    secondary_signals: list[str],
    visual_labels: list[tuple[str, float]] | None,
    source: str,
) -> dict[str, float]:
    bd = decision.score_breakdown
    if decision.action in ("merged", "uncertain") and bd:
        return bd
    return _new_report_score_breakdown(
        embedding=embedding,
        secondary_signals=secondary_signals,
        visual_labels=visual_labels,
        source=source,
    )


def _compute_incident_confidence(
    bd: dict[str, float],
    *,
    report_count: int,
    old_confidence: float,
    is_merge_or_uncertain: bool,
) -> tuple[float, dict[str, float]]:
    cw = SCORING_CONFIG["confidence_weights"]
    evidence = float(bd.get("evidence", 0.0))
    semantic = float(bd.get("semantic", 0.0))
    spatial = float(bd.get("spatial", 0.0))
    temporal = float(bd.get("temporal", 0.0))
    agreement = float(bd.get("agreement", 0.0))
    causal = float(bd.get("causal", 0.0))
    diversity = float(bd.get("diversity", 0.0))
    conf = (
        float(cw["evidence"]) * evidence
        + float(cw["semantic"]) * semantic
        + float(cw["spatial"]) * spatial
        + float(cw["temporal"]) * temporal
        + float(cw["agreement"]) * agreement
        + float(cw["causal"]) * causal
        + float(cw["diversity"]) * diversity
    )
    weighted_components = {
        "w_evidence": float(cw["evidence"]) * evidence,
        "w_semantic": float(cw["semantic"]) * semantic,
        "w_spatial": float(cw["spatial"]) * spatial,
        "w_temporal": float(cw["temporal"]) * temporal,
        "w_agreement": float(cw["agreement"]) * agreement,
        "w_causal": float(cw["causal"]) * causal,
        "w_diversity": float(cw["diversity"]) * diversity,
    }
    if report_count == 1 and evidence < 0.4:
        conf -= 0.2
    if diversity < 0.5:
        conf -= 0.15
    conf = _clamp01(conf)
    if report_count == 1:
        conf = min(conf, 0.6)
    if is_merge_or_uncertain:
        conf = max(old_confidence, conf)
    return _clamp01(conf), weighted_components


def run_ingest_common(
    repo: Any,
    nlp: NLPService,
    dedup: DedupService,
    severity: SeverityService,
    report_text: str,
    lat: float,
    lon: float,
    timestamp: datetime,
    forced_primary_type: str | None = None,
    forced_secondary_signals: list[str] | None = None,
    source: str = "text",
    visual_labels: list[tuple[str, float]] | None = None,
    reserved_report_id: Optional[int] = None,
    processing_stage: str = "final",
) -> TextReportOut:
    """Shared fusion pipeline used by FastAPI (sync) and Celery workers. Core logic unchanged from legacy _ingest_common."""

    t_wall0 = time.perf_counter()

    def _build_incident_embeddings() -> dict[int, list[float] | None]:
        incident_embeddings: dict[int, list[float] | None] = {}
        for existing_incident in repo.list_incidents():
            report_embeddings = [
                r.embedding
                for r in repo.list_reports_for_incident(existing_incident.id)
                if r.embedding is not None and len(r.embedding) > 0
            ]
            if report_embeddings:
                dim = len(report_embeddings[0])
                mean = [0.0] * dim
                for vec in report_embeddings:
                    for i, value in enumerate(vec):
                        mean[i] += value
                count = float(len(report_embeddings))
                mean = [v / count for v in mean]
                norm = sum(v * v for v in mean) ** 0.5
                incident_embeddings[existing_incident.id] = [v / norm for v in mean] if norm > 0 else None
            else:
                incident_embeddings[existing_incident.id] = None
        return incident_embeddings

    def _build_incident_contexts() -> dict[int, dict]:
        contexts: dict[int, dict] = {}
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
        for incident in repo.list_incidents():
            reports = sorted(repo.list_reports_for_incident(incident.id), key=lambda r: r.timestamp)
            sources = sorted({r.source for r in reports})
            visual_labels_list: list[str] = []
            effects: set[str] = set()
            objects: set[str] = set()
            latest_text = ""
            for report in reports:
                visual_labels_list.extend(report.visual_labels)
                latest_text = report.normalized_text
                effects.update(report.secondary_signals or [])
                text = report.normalized_text.casefold()
                for term in object_terms:
                    if term in text:
                        objects.add(term)
                for item in report.visual_labels:
                    label_name = item.split(":")[0].casefold()
                    for term in object_terms:
                        if term in label_name:
                            objects.add(term)
            latest_by_source = {}
            for report in reports:
                latest_by_source[report.source] = report
            contexts[incident.id] = {
                "sources": sources,
                "visual_labels": visual_labels_list,
                "latest_by_source": latest_by_source,
                "effects": sorted(effects),
                "objects": sorted(objects),
                "latest_text": latest_text,
            }
        return contexts

    def _derive_secondary_effects(primary_type: str, signals: list[str]) -> list[str]:
        effects = set(EVENT_CONFIG.get(primary_type, EVENT_CONFIG["other"]).get("effects", []))
        for signal in signals:
            effects.update(EVENT_CONFIG.get(signal, EVENT_CONFIG["other"]).get("effects", []))
        return sorted(effects)

    def _update_causal_chain(existing_chain: list[str], incident_primary_type: str, incoming_type: str) -> list[str]:
        chain = list(existing_chain or [incident_primary_type])
        if not chain:
            chain = [incident_primary_type]
        prev = chain[-1]
        prev_cfg = EVENT_CONFIG.get(prev, EVENT_CONFIG["other"])
        incoming_cfg = EVENT_CONFIG.get(incoming_type, EVENT_CONFIG["other"])
        is_causal_step = (
            incoming_type == prev
            or incoming_type in set(prev_cfg.get("evolves_to", []))
            or prev in set(incoming_cfg.get("can_be_caused_by", []))
        )
        if is_causal_step and (not chain or chain[-1] != incoming_type):
            chain.append(incoming_type)
        elif incoming_type not in chain:
            chain.append(incoming_type)
        return chain

    normalized = nlp.normalize_text(report_text)
    type_signals = nlp.detect_type_signals(normalized)
    incident_type = forced_primary_type or type_signals.primary_type
    secondary_signals = (
        forced_secondary_signals if forced_secondary_signals is not None else type_signals.secondary_signals
    )
    affected_count = nlp.extract_affected_count(normalized)
    embedding = nlp.generate_embedding(normalized)
    incident_embeddings = _build_incident_embeddings()
    incident_contexts = _build_incident_contexts()
    t_pre_end = time.perf_counter()

    decision = dedup.find_match(
        report_text=report_text,
        incident_type=incident_type,
        secondary_signals=secondary_signals,
        embedding=embedding,
        lat=lat,
        lon=lon,
        timestamp=timestamp,
        incidents=repo.list_incidents(),
        incident_embeddings=incident_embeddings,
        incoming_source=source,
        incoming_visual_labels=visual_labels,
        incident_contexts=incident_contexts,
    )
    for trace_item in decision.trace or []:
        repo.add_dedup_trace(trace_item)

    report_id = reserved_report_id if reserved_report_id is not None else repo.new_report_id()
    if decision.action in ("merged", "uncertain") and decision.incident is not None:
        incident = repo.get_incident(decision.incident.id)
        if incident is None:
            raise RuntimeError(f"merged incident {decision.incident.id} not found in repository")
        repo.recompute_incident_centroid(
            incident=incident,
            report=ReportRecord(
                id=report_id,
                raw_text=report_text,
                normalized_text=normalized,
                incident_type=incident_type,
                primary_type=incident_type,
                affected_count=affected_count,
                lat=lat,
                lon=lon,
                timestamp=timestamp,
                incident_id=incident.id,
                source=source,
                visual_labels=[f"{name}:{score:.3f}" for name, score in (visual_labels or [])],
                secondary_signals=secondary_signals,
                embedding=embedding,
            ),
        )
        incident.report_ids.append(report_id)
        incident.modalities = sorted(list(set(incident.modalities + [source])))
        incident.secondary_signals = list(dict.fromkeys(incident.secondary_signals + secondary_signals))
        incident.secondary_effects = sorted(
            list(set(incident.secondary_effects + _derive_secondary_effects(incident.type, secondary_signals)))
        )
        incident.causal_chain = _update_causal_chain(incident.causal_chain, incident.type, incident_type)
        incident.affected_count += affected_count
        if incident.type == incident_type:
            incident.type_match_count += 1
        incident.semantic_similarity_sum += decision.similarity
        incident.semantic_similarity_count += 1
        repo.update_incident_timestamps(incident, timestamp)
        repo.update_incident(incident)
    else:
        incident = IncidentRecord(
            id=repo.new_incident_id(),
            type=incident_type,
            lat=lat,
            lon=lon,
            report_ids=[report_id],
            modalities=[source],
            first_seen=timestamp,
            last_seen=timestamp,
            secondary_signals=secondary_signals,
            affected_count=affected_count,
            type_match_count=1,
            semantic_similarity_sum=1.0,
            semantic_similarity_count=1,
            causal_chain=[incident_type],
            secondary_effects=_derive_secondary_effects(incident_type, secondary_signals),
        )
        repo.add_incident(incident)

    report = ReportRecord(
        id=report_id,
        raw_text=report_text,
        normalized_text=normalized,
        incident_type=incident_type,
        primary_type=incident_type,
        affected_count=affected_count,
        lat=lat,
        lon=lon,
        timestamp=timestamp,
        incident_id=incident.id,
        source=source,
        visual_labels=[f"{name}:{score:.3f}" for name, score in (visual_labels or [])],
        secondary_signals=secondary_signals,
        embedding=embedding,
    )
    repo.add_report(report)

    incident.modalities = sorted(list(set(incident.modalities + [source])))
    t_fusion_end = time.perf_counter()

    report_count = len(incident.report_ids)
    previous_verification = incident.verification_state
    old_confidence = incident.confidence
    bd = _resolve_score_breakdown(
        decision,
        embedding=embedding,
        secondary_signals=secondary_signals,
        visual_labels=visual_labels,
        source=source,
    )
    computed_confidence, conf_components = _compute_incident_confidence(
        bd,
        report_count=report_count,
        old_confidence=old_confidence,
        is_merge_or_uncertain=decision.action in ("merged", "uncertain"),
    )
    incident.confidence = computed_confidence
    warn_confidence_merge_regression(
        incident.id,
        old_confidence,
        incident.confidence,
        decision.action in ("merged", "uncertain"),
    )

    _log.info(
        "ingest_score_breakdown incident=%s action=%s total_score=%.4f breakdown=%s",
        incident.id,
        decision.action,
        decision.total_score,
        bd,
    )
    _log.info(
        "ingest_confidence incident=%s report_count=%s weighted_components=%s final=%.4f",
        incident.id,
        report_count,
        conf_components,
        incident.confidence,
    )

    reports_for_v = repo.list_reports_for_incident(incident.id)
    duplicate_norm = [r for r in reports_for_v if r.normalized_text == normalized]
    primary_types_seen = {r.primary_type for r in reports_for_v}
    type_consistency = incident.type_match_count / report_count if report_count > 0 else 0.0
    avg_similarity = (
        incident.semantic_similarity_sum / incident.semantic_similarity_count
        if incident.semantic_similarity_count > 0
        else 0.0
    )
    agreement_v = (
        float(decision.agreement_score) if decision.action in ("merged", "uncertain") else float(bd.get("agreement", 1.0))
    )
    causal_v = (
        float(decision.causal_score) if decision.action in ("merged", "uncertain") else float(bd.get("causal", 1.0))
    )
    evidence_v = float(bd.get("evidence", decision.evidence_strength))
    suspicious_flags: list[str] = []
    if decision.action == "uncertain":
        suspicious_flags.append("merge_tier_uncertain_mid_band")

    ver_state, ver_reasons = derive_verification_state(
        report_count=report_count,
        confidence=incident.confidence,
        agreement_score=agreement_v,
        causal_score=causal_v,
        evidence_strength=evidence_v,
        type_consistency=type_consistency,
        avg_semantic_similarity=avg_similarity,
        primary_types_seen=primary_types_seen,
        suspicious_flags=suspicious_flags,
    )
    incident.verification_state = ver_state
    val_flags = ValidationFlagsOut(
        is_conflicting=(ver_state == "SUSPICIOUS" or (len(primary_types_seen) >= 2 and report_count >= 2)),
        is_duplicate=len(duplicate_norm) >= 2,
        is_low_evidence=evidence_v < 0.4,
    )
    incident.last_validation_flags = val_flags.model_dump()
    warn_verification_regression(
        incident.id,
        previous_verification,
        ver_state,
        verification_progression_ok(previous_verification, ver_state),
    )
    warn_duplicate_confidence_inflation(
        incident.id,
        len(duplicate_norm) >= 2,
        incident.confidence - old_confidence,
        report_count,
    )
    _log.info(
        "ingest_verification incident=%s state=%s reasoning=%s ingest_flags=%s",
        incident.id,
        ver_state,
        ver_reasons,
        suspicious_flags,
    )

    score, label, severity_score, severity_label = severity.compute_details(
        incident_type=incident.type,
        affected_count=incident.affected_count,
        report_count=report_count,
        confidence=incident.confidence,
        secondary_signals=incident.secondary_signals,
    )

    selected_trace = None
    for trace_item in reversed(decision.trace or []):
        if trace_item.get("candidate_incident_id") == incident.id:
            selected_trace = trace_item
            break

    _ft_sim = float(selected_trace["semantic_similarity"]) if selected_trace else float(decision.similarity)
    _ft_dist = float(selected_trace.get("distance_meters", 0.0)) if selected_trace else 0.0
    _ft_time = float(selected_trace.get("time_difference_minutes", 0.0)) if selected_trace else 0.0
    fusion_trace_out = FusionTraceOut(
        semantic_similarity=_ft_sim,
        distance=_ft_dist,
        time_diff=_ft_time,
        decision=str(decision.action),
    )
    incident.last_fusion_trace = fusion_trace_out.model_dump()

    merge_explanation = decision.explanation
    if decision.action in ("merged", "uncertain"):
        context = incident_contexts.get(incident.id, {})
        latest = context.get("latest_by_source", {})
        voice_note = ""
        image_note = ""
        text_note = ""
        if "voice" in incident.modalities:
            voice_raw = latest.get("voice").raw_text if latest.get("voice") else report_text if source == "voice" else ""
            voice_note = f"voice reported: {voice_raw[:80]}"
        if "image" in incident.modalities:
            image_labels_list = []
            if source == "image":
                image_labels_list = [name for name, _score in (visual_labels or [])]
            elif latest.get("image"):
                image_labels_list = [item.split(":")[0] for item in latest.get("image").visual_labels]
            if image_labels_list:
                image_note = f"image detected: {image_labels_list[0]}"
        if "text" in incident.modalities:
            text_raw = latest.get("text").normalized_text if latest.get("text") else normalized if source == "text" else ""
            text_note = f"text reported: {text_raw[:80]}"

        modality_bits = ", ".join([part for part in [voice_note, image_note, text_note] if part])
        distance = selected_trace["distance_meters"] if selected_trace else 0.0
        time_diff = selected_trace["time_difference_minutes"] if selected_trace else 0.0
        similarity = selected_trace["semantic_similarity"] if selected_trace else round(decision.similarity, 4)
        type_reasoning = "primary type match"
        if secondary_signals and incident.type in secondary_signals:
            type_reasoning = "secondary signal overlap"
        if modality_bits:
            merge_explanation = (
                f"Merged into incident {incident.id}: {modality_bits}. "
                f"Type reasoning: {type_reasoning}. "
                f"Distance {distance}m, time difference {time_diff}min, semantic similarity {similarity}."
            )

    if len(incident.modalities) > 1:
        mods = incident.modalities
        modality_phrase = ", ".join(mods[:-1]) + f", and {mods[-1]}"
    else:
        modality_phrase = incident.modalities[0] if incident.modalities else source
    fusion_summary = (
        f"{incident.type.replace('_', ' ').title()} incident confirmed by "
        f"{modality_phrase} reports in the same area."
    )
    repo.apply_incident_severity(
        incident,
        score=score,
        label=label,
        severity_score=severity_score,
        severity_label=severity_label,
    )
    previous_severity_tier = incident.severity_tier
    incident = compute_severity(incident)
    incident.confidence_history.append(incident.confidence)
    incident.verification_history.append(incident.verification_state)
    incident.severity_history.append(incident.severity_tier or "LOW")
    warn_severity_jump(incident.id, previous_severity_tier, incident.severity_tier)
    repo.update_incident(incident)
    t_ingest_end = time.perf_counter()

    _log.info(
        "ingest_timing incident=%s preprocess_ms=%.2f fusion_ms=%.2f ingestion_ms=%.2f total_ms=%.2f",
        incident.id,
        (t_pre_end - t_wall0) * 1000.0,
        (t_fusion_end - t_pre_end) * 1000.0,
        (t_ingest_end - t_fusion_end) * 1000.0,
        (t_ingest_end - t_wall0) * 1000.0,
    )

    sb = ScoreBreakdownOut(
        semantic=float(bd.get("semantic", 0.0)),
        spatial=float(bd.get("spatial", 0.0)),
        temporal=float(bd.get("temporal", 0.0)),
        agreement=float(bd.get("agreement", 0.0)),
        causal=float(bd.get("causal", 0.0)),
        final=float(bd.get("final", decision.total_score)),
    )

    _stage = processing_stage if processing_stage in ("ingested", "stage1", "stage2", "final") else "final"
    _total_ms = (t_ingest_end - t_wall0) * 1000.0

    return TextReportOut(
        normalized_report=normalized,
        incident_id=incident.id,
        merge_decision=decision.action,
        merge_explanation=merge_explanation,
        primary_type=incident_type,
        secondary_signals=secondary_signals,
        modalities=incident.modalities,
        fusion_summary=fusion_summary,
        confidence=incident.confidence,
        verification_state=incident.verification_state,
        score_breakdown=sb,
        severity=SeverityOut(score=score, label=label),
        severity_tier=incident.severity_tier,
        severity_reason=incident.severity_reason,
        severity_source=incident.severity_source,
        fusion_trace=fusion_trace_out,
        processing_stage=_stage,
        validation_flags=val_flags,
        processing_time_ms=_total_ms,
        timing_preprocessing_ms=(t_pre_end - t_wall0) * 1000.0,
        timing_fusion_ms=(t_fusion_end - t_pre_end) * 1000.0,
        timing_ingestion_ms=(t_ingest_end - t_fusion_end) * 1000.0,
    )
