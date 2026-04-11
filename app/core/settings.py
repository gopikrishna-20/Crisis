from __future__ import annotations

import os


def _env_bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).lower() in ("1", "true", "yes")


def get_settings() -> dict[str, object]:
    redis_url = os.getenv("REDIS_URL", "").strip()
    broker = os.getenv("CELERY_BROKER_URL", redis_url or "redis://localhost:6379/0")
    result_backend = os.getenv("CELERY_RESULT_BACKEND", broker)
    upload_dir = os.getenv("UPLOAD_DIR", os.path.join(os.getcwd(), "data", "uploads"))
    async_ingest = bool(redis_url) and os.getenv("ASYNC_INGEST", "true").lower() in ("1", "true", "yes")
    _gm = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
    return {
        "redis_url": redis_url,
        "celery_broker_url": broker,
        "celery_result_backend": result_backend,
        "upload_dir": upload_dir,
        "async_ingest": async_ingest,
        "debug_force_llm_failure": _env_bool("DEBUG_FORCE_LLM_FAILURE"),
        "debug_force_high_severity": _env_bool("DEBUG_FORCE_HIGH_SEVERITY"),
        "groq_model": _gm or "llama-3.3-70b-versatile",
    }
