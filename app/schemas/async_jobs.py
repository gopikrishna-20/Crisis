from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class AsyncReportAccepted(BaseModel):
    status: Literal["processing"] = "processing"
    report_id: int
    task_id: str


class TaskStatusOut(BaseModel):
    status: Literal["PENDING", "STARTED", "SUCCESS", "FAILURE"] = "PENDING"
    report_id: Optional[int] = None
    incident_id: Optional[int] = None
    partial: dict[str, Any] = Field(default_factory=dict)
    final: Optional[dict[str, Any]] = None
    error: Optional[str] = None
