from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from app.celery_app import celery_app
from app.core.settings import get_settings
from app.queue.priority import HIGH_Q, run_stage2_lightweight, should_upgrade_queue, stage1_queue_for_modality
from app.schemas.report import TextReportOut, VideoReportOut, VoiceReportOut
from app.services.dedup import DedupService
from app.services.ingest_pipeline import run_ingest_common
from app.services.nlp import NLPService
from app.services.severity import SeverityService
from app.services.video import VideoService
from app.services.voice import WhisperVoiceService
from app.services.vision import CLIPVisionService
from app.storage.redis_state import RedisJobStore, RedisRepository

logger = logging.getLogger("incident_tasks")


def _merge_task_meta(job_store: RedisJobStore, meta_task_id: str, patch: dict[str, Any]) -> None:
    cur = job_store.get_task_meta(meta_task_id) or {}
    cur.update(patch)
    job_store.save_task_meta(meta_task_id, cur)


def _worker_services() -> tuple[RedisRepository, NLPService, DedupService, SeverityService, CLIPVisionService, WhisperVoiceService, VideoService, RedisJobStore]:
    s = get_settings()
    redis_url = str(s["redis_url"])
    if not redis_url:
        raise RuntimeError("REDIS_URL is required for Celery workers")
    repo = RedisRepository(redis_url)
    jobs = RedisJobStore(redis_url)
    return (
        repo,
        NLPService(),
        DedupService(),
        SeverityService(),
        CLIPVisionService(),
        WhisperVoiceService(model_name="base"),
        VideoService(),
        jobs,
    )


def _video_sample_signals(video_path: str, vision: CLIPVisionService, video: VideoService) -> dict[str, Any]:
    frames = video.extract_frames(video_path)
    if not frames:
        return {"signal_strength": 0.0, "confidence_estimate": 0.0, "richness": 0.0}
    import cv2
    from PIL import Image

    frame = frames[0]
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    pil_image = Image.fromarray(rgb)
    result = vision.classify_image(pil_image)
    top = result.top_labels[0] if result.top_labels else ("none", 0.0)
    conf = float(top[1])
    return {
        "signal_strength": conf,
        "confidence_estimate": conf,
        "richness": min(1.0, len(frames) / 4.0),
        "sample_label": top[0],
    }


@celery_app.task(
    bind=True,
    name="app.tasks.analyze_and_fuse_report",
    max_retries=4,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=120,
    retry_jitter=True,
)
def analyze_and_fuse_report(self, report_id: int, skip_reroute: bool = False, public_task_id: str | None = None) -> dict[str, Any]:
    celery_id = self.request.id or "local"
    meta_id = public_task_id or celery_id

    repo, nlp, dedup, severity, vision, voice, video, job_store = _worker_services()
    pending = job_store.get_pending(report_id)
    if not pending:
        _merge_task_meta(job_store, meta_id, {"status": "FAILURE", "report_id": report_id, "error": "pending payload missing"})
        return {"ok": False, "error": "missing pending"}

    if not pending.get("public_task_id"):
        pending["public_task_id"] = meta_id
        job_store.save_pending(report_id, pending)

    meta_id = str(pending.get("public_task_id") or meta_id)

    modality = str(pending["modality"])
    initial_queue = str(pending.get("initial_queue") or stage1_queue_for_modality(modality))

    _merge_task_meta(
        job_store,
        meta_id,
        {
            "status": "STARTED",
            "report_id": report_id,
            "partial": {"stage1": pending.get("stage1", {}), "modality": modality},
            "final": None,
            "incident_id": None,
        },
    )

    def _voice_quick(path: str) -> str:
        return voice.transcribe_audio(path)

    try:
        if not skip_reroute:
            partial_stage2 = run_stage2_lightweight(
                modality,
                pending,
                nlp_normalize=nlp.normalize_text,
                vision_classify_bytes=vision,
                voice_transcribe_path=_voice_quick,
                video_sample_classify=lambda p: _video_sample_signals(p, vision, video),
            )
            partial_stage2["stage1"] = pending.get("stage1", {})
            _merge_task_meta(job_store, meta_id, {"partial": partial_stage2})

            if should_upgrade_queue(initial_queue, partial_stage2) and initial_queue != HIGH_Q:
                analyze_and_fuse_report.apply_async(
                    args=[report_id],
                    kwargs={"skip_reroute": True, "public_task_id": meta_id},
                    queue=HIGH_Q,
                )
                _merge_task_meta(
                    job_store,
                    meta_id,
                    {
                        "status": "STARTED",
                        "partial": {**partial_stage2, "requeued_to_high_priority": True},
                    },
                )
                return {"ok": True, "requeued": True}

        lat = float(pending["lat"])
        lon = float(pending["lon"])
        ts = datetime.fromisoformat(str(pending["timestamp"]).replace("Z", "+00:00"))
        text_out: TextReportOut

        if modality == "text":
            text_out = run_ingest_common(
                repo,
                nlp,
                dedup,
                severity,
                report_text=str(pending["report_text"]),
                lat=lat,
                lon=lon,
                timestamp=ts,
                source="text",
                reserved_report_id=report_id,
            )
            final_payload = text_out.model_dump()
        elif modality == "image":
            path = pending.get("file_path")
            if not path or not Path(path).exists():
                raise FileNotFoundError("image file missing")
            data = Path(path).read_bytes()
            vr = vision.analyze_image_bytes(data)
            text_out = run_ingest_common(
                repo,
                nlp,
                dedup,
                severity,
                report_text=vr.summary_text,
                lat=lat,
                lon=lon,
                timestamp=ts,
                forced_primary_type=vr.primary_type,
                forced_secondary_signals=vr.secondary_signals,
                source="image",
                visual_labels=vr.top_labels,
                reserved_report_id=report_id,
            )
            final_payload = text_out.model_dump()
        elif modality == "voice":
            path = pending.get("file_path")
            if not path or not Path(path).exists():
                raise FileNotFoundError("voice file missing")
            transcript = " ".join(voice.transcribe_audio(path).split()).strip()
            if not transcript:
                raise ValueError("empty transcript")
            text_out = run_ingest_common(
                repo,
                nlp,
                dedup,
                severity,
                report_text=transcript,
                lat=lat,
                lon=lon,
                timestamp=ts,
                source="voice",
                reserved_report_id=report_id,
            )
            final_payload = VoiceReportOut(transcript=transcript, **text_out.model_dump()).model_dump()
        elif modality == "video":
            path = pending.get("file_path")
            if not path or not Path(path).exists():
                raise FileNotFoundError("video file missing")
            vres = video.process_video(path, vision)
            text_out = run_ingest_common(
                repo,
                nlp,
                dedup,
                severity,
                report_text=vres.summary,
                lat=lat,
                lon=lon,
                timestamp=ts,
                forced_primary_type=vres.primary_type,
                forced_secondary_signals=vres.secondary_signals,
                source="video",
                visual_labels=vres.top_labels,
                reserved_report_id=report_id,
            )
            final_payload = VideoReportOut(
                frame_count=vres.frame_count,
                video_evidence=vres.video_evidence,
                **text_out.model_dump(),
            ).model_dump()
        else:
            raise ValueError(f"unknown modality {modality}")

        incident_id = int(text_out.incident_id)
        _merge_task_meta(
            job_store,
            meta_id,
            {
                "status": "SUCCESS",
                "report_id": report_id,
                "incident_id": incident_id,
                "final": final_payload,
            },
        )

        fp = pending.get("file_path")
        if fp and Path(fp).exists():
            try:
                Path(fp).unlink()
            except OSError:
                logger.warning("Could not delete upload %s", fp)
        job_store.delete_pending(report_id)

        return {"ok": True, "incident_id": incident_id}
    except Exception as exc:  # noqa: BLE001
        logger.exception("analyze_and_fuse_report failed report_id=%s", report_id)
        _merge_task_meta(job_store, meta_id, {"status": "FAILURE", "report_id": report_id, "error": str(exc)})
        raise


__all__ = ["analyze_and_fuse_report"]
