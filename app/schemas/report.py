from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class TextReportIn(BaseModel):
    report_text: str = Field(min_length=1)
    lat: float
    lon: float
    timestamp: datetime


class SeverityOut(BaseModel):
    score: float
    label: str


class TextReportOut(BaseModel):
    normalized_report: str
    incident_id: int
    merge_decision: str
    merge_explanation: str
    primary_type: str
    secondary_signals: list[str] = Field(default_factory=list)
    modalities: list[str] = Field(default_factory=list)
    fusion_summary: str
    confidence: float
    severity: SeverityOut


class VoiceReportOut(TextReportOut):
    transcript: str


class VideoReportOut(TextReportOut):
    frame_count: int
    video_evidence: dict[str, int]


class ReportDebugOut(BaseModel):
    id: int
    raw_text: str
    normalized_text: str
    incident_type: str
    primary_type: str
    secondary_signals: list[str] = Field(default_factory=list)
    source: str
    visual_labels: list[str] = Field(default_factory=list)
    affected_count: int
    lat: float
    lon: float
    timestamp: datetime
    incident_id: int
    confidence: float
    embedding: Optional[list[float]] = None
