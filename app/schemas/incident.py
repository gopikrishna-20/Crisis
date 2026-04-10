from __future__ import annotations

from datetime import datetime
from typing import List

from pydantic import BaseModel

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
    severity: SeverityOut
