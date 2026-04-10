from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.incident import IncidentOut
from app.schemas.report import ReportDebugOut, SeverityOut
from app.services.dedup import DedupService
from app.services.nlp import NLPService
from app.storage.repository import InMemoryRepository

def build_router(repo: InMemoryRepository, nlp: NLPService, dedup: DedupService) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["debug"])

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
                    severity=SeverityOut(score=incident.severity.score, label=incident.severity.label),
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
