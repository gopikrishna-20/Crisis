from __future__ import annotations

from fastapi import FastAPI

from app.api.debug import build_router as build_debug_router
from app.api.reports import build_router as build_reports_router
from app.services.dedup import DedupService
from app.services.nlp import NLPService
from app.services.severity import SeverityService
from app.services.video import VideoService
from app.services.voice import WhisperVoiceService
from app.services.vision import CLIPVisionService
from app.storage.repository import InMemoryRepository

def create_app() -> FastAPI:
    app = FastAPI(title="Incident Fusion MVP")

    repo = InMemoryRepository()
    nlp = NLPService()
    dedup = DedupService()
    severity = SeverityService()
    vision = CLIPVisionService()
    voice = WhisperVoiceService(model_name="base")
    video = VideoService()

    app.include_router(
        build_reports_router(repo=repo, nlp=nlp, dedup=dedup, severity=severity, vision=vision, voice=voice, video=video)
    )
    app.include_router(build_debug_router(repo=repo, nlp=nlp, dedup=dedup))

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
