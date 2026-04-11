from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class SeverityRecord:
    score: float
    label: str
    severity_score: float = 0.0
    severity_label: str = "LOW"


@dataclass
class IncidentRecord:
    id: int
    type: str
    lat: float
    lon: float
    report_ids: List[int] = field(default_factory=list)
    modalities: List[str] = field(default_factory=list)
    first_seen: datetime = field(default_factory=datetime.utcnow)
    last_seen: datetime = field(default_factory=datetime.utcnow)
    secondary_signals: List[str] = field(default_factory=list)
    affected_count: int = 0
    confidence: float = 0.0
    type_match_count: int = 0
    semantic_similarity_sum: float = 0.0
    semantic_similarity_count: int = 0
    causal_chain: List[str] = field(default_factory=list)
    secondary_effects: List[str] = field(default_factory=list)
    verification_state: str = "UNVERIFIED"
    severity: SeverityRecord = field(default_factory=lambda: SeverityRecord(score=0.0, label="LOW"))
    severity_tier: str | None = None
    severity_reason: str | None = None
    severity_source: str | None = None
    confidence_history: List[float] = field(default_factory=list)
    severity_history: List[str] = field(default_factory=list)
    verification_history: List[str] = field(default_factory=list)
    last_fusion_trace: Optional[Dict[str, Any]] = None
    last_validation_flags: Optional[Dict[str, bool]] = None


@dataclass
class ReportRecord:
    id: int
    raw_text: str
    normalized_text: str
    incident_type: str
    primary_type: str
    affected_count: int
    lat: float
    lon: float
    timestamp: datetime
    incident_id: int
    source: str = "text"
    visual_labels: List[str] = field(default_factory=list)
    secondary_signals: List[str] = field(default_factory=list)
    embedding: Optional[List[float]] = None
