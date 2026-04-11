from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class TextReportIn(BaseModel):
    report_text: str = Field(min_length=1)
    lat: float
    lon: float
    timestamp: datetime


class SeverityOut(BaseModel):
    score: float
    label: str


class ScoreBreakdownOut(BaseModel):
    semantic: float = 0.0
    spatial: float = 0.0
    temporal: float = 0.0
    agreement: float = 0.0
    causal: float = 0.0
    final: float = 0.0


class FusionTraceOut(BaseModel):
    semantic_similarity: float = 0.0
    distance: float = 0.0
    time_diff: float = 0.0
    decision: str = ""


class ValidationFlagsOut(BaseModel):
    is_conflicting: bool = False
    is_duplicate: bool = False
    is_low_evidence: bool = False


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
    verification_state: str = "UNVERIFIED"
    score_breakdown: ScoreBreakdownOut = Field(default_factory=ScoreBreakdownOut)
    severity: SeverityOut
    severity_tier: str | None = None
    severity_reason: str | None = None
    severity_source: str | None = None
    fusion_trace: FusionTraceOut | None = None
    processing_stage: Literal["ingested", "stage1", "stage2", "final"] = "final"
    validation_flags: ValidationFlagsOut | None = None
    processing_time_ms: float | None = None
    timing_preprocessing_ms: float | None = None
    timing_fusion_ms: float | None = None
    timing_ingestion_ms: float | None = None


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
