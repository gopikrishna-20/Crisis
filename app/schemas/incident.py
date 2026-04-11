from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.report import SeverityOut


class IncidentOut(BaseModel):
    id: int
    type: str
    lat: float
    lon: float
    report_ids: List[int]
    modalities: List[str]
    first_seen: datetime
    last_seen: datetime
    confidence: float
    verification_state: str = "UNVERIFIED"
    severity: SeverityOut
    severity_tier: str | None = None
    severity_reason: str | None = None


class IncidentFullDebugOut(BaseModel):
    """Full persisted incident snapshot for observability / demos."""

    id: int
    type: str
    lat: float
    lon: float
    report_ids: List[int]
    modalities: List[str]
    first_seen: datetime
    last_seen: datetime
    confidence: float
    verification_state: str = "UNVERIFIED"
    severity: SeverityOut
    severity_tier: str | None = None
    severity_reason: str | None = None
    severity_source: str | None = None
    causal_chain: List[str] = Field(default_factory=list)
    secondary_effects: List[str] = Field(default_factory=list)
    secondary_signals: List[str] = Field(default_factory=list)
    affected_count: int = 0
    confidence_history: List[float] = Field(default_factory=list)
    severity_history: List[str] = Field(default_factory=list)
    verification_history: List[str] = Field(default_factory=list)
    last_fusion_trace: Optional[Dict[str, Any]] = None
    last_validation_flags: Optional[Dict[str, bool]] = None
