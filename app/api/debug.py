from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas.incident import IncidentFullDebugOut, IncidentOut
from app.schemas.report import ReportDebugOut, SeverityOut
from app.services.dedup import DedupService
from app.services.nlp import NLPService


def build_router(repo: Any, nlp: NLPService, dedup: DedupService) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["debug"])

    @router.get("/debug/incidents", response_model=list[IncidentFullDebugOut])
    def list_incidents_full() -> list[IncidentFullDebugOut]:
        items: list[IncidentFullDebugOut] = []
        for incident in repo.list_incidents():
            items.append(
                IncidentFullDebugOut(
                    id=incident.id,
                    type=incident.type,
                    lat=incident.lat,
                    lon=incident.lon,
                    report_ids=incident.report_ids,
                    modalities=incident.modalities,
                    first_seen=incident.first_seen,
                    last_seen=incident.last_seen,
                    confidence=incident.confidence,
                    verification_state=incident.verification_state,
                    severity=SeverityOut(score=incident.severity.score, label=incident.severity.label),
                    severity_tier=incident.severity_tier,
                    severity_reason=incident.severity_reason,
                    severity_source=incident.severity_source,
                    causal_chain=list(incident.causal_chain or []),
                    secondary_effects=list(incident.secondary_effects or []),
                    secondary_signals=list(incident.secondary_signals or []),
                    affected_count=incident.affected_count,
                    confidence_history=list(incident.confidence_history or []),
                    severity_history=list(incident.severity_history or []),
                    verification_history=list(incident.verification_history or []),
                    last_fusion_trace=incident.last_fusion_trace,
                    last_validation_flags=incident.last_validation_flags,
                )
            )
        return items

    @router.get("/incidents", response_model=list[IncidentOut])
    def list_incidents() -> list[IncidentOut]:
        items = []
        for incident in repo.list_incidents():
            items.append(
                IncidentOut(
                    id=incident.id,
                    type=incident.type,
                    lat=incident.lat,
                    lon=incident.lon,
                    report_ids=incident.report_ids,
                    modalities=incident.modalities,
                    first_seen=incident.first_seen,
                    last_seen=incident.last_seen,
                    confidence=incident.confidence,
                    verification_state=incident.verification_state,
                    severity=SeverityOut(score=incident.severity.score, label=incident.severity.label),
                    severity_tier=incident.severity_tier,
                    severity_reason=incident.severity_reason,
                )
            )
        return items

    @router.get("/reports/{report_id}", response_model=ReportDebugOut)
    def get_report(report_id: int) -> ReportDebugOut:
        report = repo.get_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="report not found")
        incident = repo.get_incident(report.incident_id)

        return ReportDebugOut(
            id=report.id,
            raw_text=report.raw_text,
            normalized_text=report.normalized_text,
            incident_type=report.incident_type,
            primary_type=report.primary_type,
            secondary_signals=report.secondary_signals,
            source=report.source,
            visual_labels=report.visual_labels,
            affected_count=report.affected_count,
            lat=report.lat,
            lon=report.lon,
            timestamp=report.timestamp,
            incident_id=report.incident_id,
            confidence=incident.confidence if incident else 0.0,
            embedding=report.embedding,
        )

    @router.get("/debug/dedup-trace")
    def dedup_trace() -> list[dict]:
        return repo.list_dedup_traces()

    @router.get("/debug/embedding-test")
    def embedding_test() -> dict:
        fire = nlp.embedding_debug_stats("fire in market")
        blaze = nlp.embedding_debug_stats("blaze in market")
        explosion = nlp.embedding_debug_stats("explosion in factory")
        blast = nlp.embedding_debug_stats("blast in factory")
        accident = nlp.embedding_debug_stats("road accident at junction")

        fire_vec = nlp.generate_embedding(nlp.normalize_text("fire in market"))
        blaze_vec = nlp.generate_embedding(nlp.normalize_text("blaze in market"))
        explosion_vec = nlp.generate_embedding(nlp.normalize_text("explosion in factory"))
        blast_vec = nlp.generate_embedding(nlp.normalize_text("blast in factory"))
        accident_vec = nlp.generate_embedding(nlp.normalize_text("road accident at junction"))

        return {
            "sample_embedding": fire,
            "samples": {
                "fire": fire,
                "blaze": blaze,
                "explosion": explosion,
                "blast": blast,
                "accident": accident,
            },
            "similarities": {
                "fire_vs_blaze": round(dedup._cosine_similarity(fire_vec, blaze_vec), 4),
                "explosion_vs_blast": round(dedup._cosine_similarity(explosion_vec, blast_vec), 4),
                "fire_vs_accident": round(dedup._cosine_similarity(fire_vec, accident_vec), 4),
            },
        }

    return router
