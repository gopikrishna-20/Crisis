from __future__ import annotations

from celery.result import AsyncResult
from fastapi import APIRouter, HTTPException

from app.celery_app import celery_app
from app.core.settings import get_settings
from app.schemas.async_jobs import TaskStatusOut
from app.storage.redis_state import RedisJobStore


def build_status_router() -> APIRouter:
    router = APIRouter(prefix="/api", tags=["status"])
    settings = get_settings()
    redis_url = str(settings["redis_url"] or "")

    @router.get("/status/{task_id}", response_model=TaskStatusOut)
    def get_task_status(task_id: str) -> TaskStatusOut:
        if not redis_url:
            raise HTTPException(status_code=503, detail="Async status requires REDIS_URL and async ingest mode")
        job_store = RedisJobStore(redis_url)
        meta = job_store.get_task_meta(task_id) or {}
        ar = AsyncResult(task_id, app=celery_app)
        celery_state = ar.state or "PENDING"

        def _normalize(s: str) -> str:
            if s in ("PENDING", "STARTED", "SUCCESS", "FAILURE"):
                return s
            if s == "RETRY":
                return "STARTED"
            return "PENDING"

        meta_status = meta.get("status")
        if meta_status:
            status = _normalize(str(meta_status))
        else:
            status = _normalize(str(celery_state))

        if celery_state == "FAILURE" and status != "SUCCESS":
            status = "FAILURE"

        err = meta.get("error")
        if status == "FAILURE" and not err and ar.info:
            err = str(ar.info)

        return TaskStatusOut(
            status=status,
            report_id=meta.get("report_id"),
            incident_id=meta.get("incident_id"),
            partial=dict(meta.get("partial") or {}),
            final=meta.get("final"),
            error=err,
        )

    return router
