from __future__ import annotations

from celery import Celery
from kombu import Queue

from app.core.settings import get_settings

_settings = get_settings()

celery_app = Celery(
    "incident_fusion",
    broker=str(_settings["celery_broker_url"]),
    backend=str(_settings["celery_result_backend"]),
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,
    task_soft_time_limit=3300,
    task_queues=(
        Queue("high_priority_queue", routing_key="high"),
        Queue("medium_priority_queue", routing_key="medium"),
        Queue("low_priority_queue", routing_key="low"),
    ),
    task_default_queue="medium_priority_queue",
    task_routes={
        "app.tasks.analyze_and_fuse_report": {"queue": "medium_priority_queue"},
    },
)

# Register task modules
import app.tasks  # noqa: E402, F401
