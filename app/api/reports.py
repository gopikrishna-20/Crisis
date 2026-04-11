from __future__ import annotations

from datetime import datetime
import os
import tempfile
from pathlib import Path
from typing import Any, Union

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from app.core.settings import get_settings
from app.queue.priority import stage1_metadata_hints, stage1_queue_for_modality
from app.schemas.async_jobs import AsyncReportAccepted
from app.schemas.report import SeverityOut, TextReportIn, TextReportOut, VideoReportOut, VoiceReportOut
from app.services.dedup import DedupService
from app.services.ingest_pipeline import run_ingest_common
from app.services.nlp import NLPService
from app.services.severity import SeverityService
from app.services.video import VideoService
from app.services.voice import WhisperVoiceService
from app.services.vision import CLIPVisionService
from app.storage.redis_state import RedisJobStore
from app.tasks import analyze_and_fuse_report


def build_router(
    repo: Any,
    nlp: NLPService,
    dedup: DedupService,
    severity: SeverityService,
    vision: CLIPVisionService,
    voice: WhisperVoiceService,
    video: VideoService,
    redis_url: str | None = None,
    async_ingest: bool = False,
) -> APIRouter:
    router = APIRouter(prefix="/api/reports", tags=["reports"])
    settings = get_settings()
    upload_dir = str(settings["upload_dir"])
    job_store = RedisJobStore(redis_url) if redis_url and async_ingest else None

    def _ensure_upload_dir() -> None:
        Path(upload_dir).mkdir(parents=True, exist_ok=True)

    def _ingest_sync(
        report_text: str,
        lat: float,
        lon: float,
        timestamp: datetime,
        forced_primary_type: str | None = None,
        forced_secondary_signals: list[str] | None = None,
        source: str = "text",
        visual_labels: list[tuple[str, float]] | None = None,
    ) -> TextReportOut:
        return run_ingest_common(
            repo,
            nlp,
            dedup,
            severity,
            report_text=report_text,
            lat=lat,
            lon=lon,
            timestamp=timestamp,
            forced_primary_type=forced_primary_type,
            forced_secondary_signals=forced_secondary_signals,
            source=source,
            visual_labels=visual_labels,
            reserved_report_id=None,
        )

    @router.post("/text", response_model=None)
    def ingest_text_report(payload: TextReportIn, response: Response) -> Union[TextReportOut, AsyncReportAccepted]:
        if async_ingest and job_store:
            report_id = repo.new_report_id()
            queue = stage1_queue_for_modality("text")
            stage1 = stage1_metadata_hints("text", {"text_length": len(payload.report_text)})
            pending = {
                "modality": "text",
                "report_text": payload.report_text,
                "lat": payload.lat,
                "lon": payload.lon,
                "timestamp": payload.timestamp.isoformat(),
                "initial_queue": queue,
                "stage1": stage1,
            }
            job_store.save_pending(report_id, pending)
            async_result = analyze_and_fuse_report.apply_async(args=[report_id], kwargs={}, queue=queue)
            job_store.save_task_meta(
                async_result.id,
                {"status": "PENDING", "report_id": report_id, "partial": {"stage1": stage1}, "final": None, "incident_id": None},
            )
            response.status_code = 202
            return AsyncReportAccepted(report_id=report_id, task_id=async_result.id)
        return _ingest_sync(
            report_text=payload.report_text,
            lat=payload.lat,
            lon=payload.lon,
            timestamp=payload.timestamp,
            source="text",
        )

    @router.post("/image", response_model=None)
    async def ingest_image_report(
        response: Response,
        image: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        timestamp: str = Form(...),
    ) -> Union[TextReportOut, AsyncReportAccepted]:
        try:
            parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="timestamp must be ISO format") from exc

        image_bytes = await image.read()
        if not image_bytes:
            raise HTTPException(status_code=400, detail="empty image")

        if async_ingest and job_store:
            report_id = repo.new_report_id()
            _ensure_upload_dir()
            ext = os.path.splitext(image.filename or "img.jpg")[1] or ".jpg"
            path = str(Path(upload_dir) / f"{report_id}{ext}")
            Path(path).write_bytes(image_bytes)
            queue = stage1_queue_for_modality("image")
            stage1 = stage1_metadata_hints("image", {"file_size_bytes": len(image_bytes)})
            pending = {
                "modality": "image",
                "lat": lat,
                "lon": lon,
                "timestamp": parsed_timestamp.isoformat(),
                "file_path": path,
                "file_size_bytes": len(image_bytes),
                "initial_queue": queue,
                "stage1": stage1,
            }
            job_store.save_pending(report_id, pending)
            async_result = analyze_and_fuse_report.apply_async(args=[report_id], kwargs={}, queue=queue)
            job_store.save_task_meta(
                async_result.id,
                {"status": "PENDING", "report_id": report_id, "partial": {"stage1": stage1}, "final": None, "incident_id": None},
            )
            response.status_code = 202
            return AsyncReportAccepted(report_id=report_id, task_id=async_result.id)

        vision_result = vision.analyze_image_bytes(image_bytes)
        return _ingest_sync(
            report_text=vision_result.summary_text,
            lat=lat,
            lon=lon,
            timestamp=parsed_timestamp,
            forced_primary_type=vision_result.primary_type,
            forced_secondary_signals=vision_result.secondary_signals,
            source="image",
            visual_labels=vision_result.top_labels,
        )

    @router.post("/voice", response_model=None)
    async def ingest_voice_report(
        response: Response,
        audio: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        timestamp: str = Form(...),
    ) -> Union[VoiceReportOut, AsyncReportAccepted]:
        try:
            parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="timestamp must be ISO format") from exc

        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="empty audio")

        if async_ingest and job_store:
            report_id = repo.new_report_id()
            _ensure_upload_dir()
            suffix = os.path.splitext(audio.filename or "audio.wav")[1] or ".wav"
            path = str(Path(upload_dir) / f"{report_id}{suffix}")
            Path(path).write_bytes(audio_bytes)
            queue = stage1_queue_for_modality("voice")
            stage1 = stage1_metadata_hints("voice", {"file_size_bytes": len(audio_bytes)})
            pending = {
                "modality": "voice",
                "lat": lat,
                "lon": lon,
                "timestamp": parsed_timestamp.isoformat(),
                "file_path": path,
                "file_size_bytes": len(audio_bytes),
                "initial_queue": queue,
                "stage1": stage1,
            }
            job_store.save_pending(report_id, pending)
            async_result = analyze_and_fuse_report.apply_async(args=[report_id], kwargs={}, queue=queue)
            job_store.save_task_meta(
                async_result.id,
                {"status": "PENDING", "report_id": report_id, "partial": {"stage1": stage1}, "final": None, "incident_id": None},
            )
            response.status_code = 202
            return AsyncReportAccepted(report_id=report_id, task_id=async_result.id)

        suffix = os.path.splitext(audio.filename or "audio.wav")[1] or ".wav"
        temp_file = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(audio_bytes)
                temp_file = tmp.name

            transcript = voice.transcribe_audio(temp_file)
        finally:
            if temp_file and os.path.exists(temp_file):
                os.unlink(temp_file)

        cleaned_transcript = " ".join(transcript.split()).strip()
        voice._logger.info("Cleaned transcript: %s", cleaned_transcript)
        if not cleaned_transcript:
            raise HTTPException(status_code=400, detail="could not transcribe audio")

        text_result = _ingest_sync(
            report_text=cleaned_transcript,
            lat=lat,
            lon=lon,
            timestamp=parsed_timestamp,
            source="voice",
        )
        return VoiceReportOut(transcript=cleaned_transcript, **text_result.model_dump())

    @router.post("/video", response_model=None)
    async def ingest_video_report(
        response: Response,
        video_file: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        timestamp: str = Form(...),
    ) -> Union[VideoReportOut, AsyncReportAccepted]:
        try:
            parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="timestamp must be ISO format") from exc

        video_bytes = await video_file.read()
        if not video_bytes:
            raise HTTPException(status_code=400, detail="empty video")

        if async_ingest and job_store:
            report_id = repo.new_report_id()
            _ensure_upload_dir()
            suffix = os.path.splitext(video_file.filename or "video.mp4")[1] or ".mp4"
            path = str(Path(upload_dir) / f"{report_id}{suffix}")
            Path(path).write_bytes(video_bytes)
            queue = stage1_queue_for_modality("video")
            stage1 = stage1_metadata_hints("video", {"file_size_bytes": len(video_bytes)})
            pending = {
                "modality": "video",
                "lat": lat,
                "lon": lon,
                "timestamp": parsed_timestamp.isoformat(),
                "file_path": path,
                "file_size_bytes": len(video_bytes),
                "initial_queue": queue,
                "stage1": stage1,
            }
            job_store.save_pending(report_id, pending)
            async_result = analyze_and_fuse_report.apply_async(args=[report_id], kwargs={}, queue=queue)
            job_store.save_task_meta(
                async_result.id,
                {"status": "PENDING", "report_id": report_id, "partial": {"stage1": stage1}, "final": None, "incident_id": None},
            )
            response.status_code = 202
            return AsyncReportAccepted(report_id=report_id, task_id=async_result.id)

        suffix = os.path.splitext(video_file.filename or "video.mp4")[1] or ".mp4"
        temp_file = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(video_bytes)
                temp_file = tmp.name

            video_result = video.process_video(temp_file, vision)
        finally:
            if temp_file and os.path.exists(temp_file):
                os.unlink(temp_file)

        text_result = _ingest_sync(
            report_text=video_result.summary,
            lat=lat,
            lon=lon,
            timestamp=parsed_timestamp,
            forced_primary_type=video_result.primary_type,
            forced_secondary_signals=video_result.secondary_signals,
            source="video",
            visual_labels=video_result.top_labels,
        )
        return VideoReportOut(
            frame_count=video_result.frame_count,
            video_evidence=video_result.video_evidence,
            **text_result.model_dump(),
        )

    return router
