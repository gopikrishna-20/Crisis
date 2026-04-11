from __future__ import annotations

import logging
from typing import Optional

from app.storage.models import IncidentRecord

_log = logging.getLogger("incident_consistency")

_SEV = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


def _rank(t: Optional[str]) -> int:
    if not t:
        return -1
    return _SEV.get(str(t).upper(), -1)


def warn_confidence_merge_regression(
    incident_id: int,
    previous_confidence: float,
    new_confidence: float,
    is_merge: bool,
) -> None:
    if not is_merge:
        return
    if new_confidence + 1e-9 < previous_confidence:
        _log.warning(
            "consistency incident=%s confidence decreased after merge: %.4f -> %.4f",
            incident_id,
            previous_confidence,
            new_confidence,
        )


def warn_severity_jump(
    incident_id: int,
    previous_tier: Optional[str],
    new_tier: Optional[str],
) -> None:
    if previous_tier is None or new_tier is None:
        return
    pr, nr = _rank(previous_tier), _rank(new_tier)
    if pr >= 0 and nr >= 0 and nr < pr - 0.5:
        _log.warning(
            "consistency incident=%s severity tier dropped sharply: %s -> %s",
            incident_id,
            previous_tier,
            new_tier,
        )


def warn_verification_regression(
    incident_id: int,
    previous_state: Optional[str],
    new_state: str,
    valid_progression: bool,
) -> None:
    if previous_state is None:
        return
    if not valid_progression and previous_state != new_state:
        _log.warning(
            "consistency incident=%s verification changed %s -> %s (unexpected path)",
            incident_id,
            previous_state,
            new_state,
        )


def verification_progression_ok(prev: Optional[str], new: str) -> bool:
    """Heuristic: allow common forward paths and stable repeats."""
    if prev is None or prev == new:
        return True
    order = [
        "UNVERIFIED",
        "UNVERIFIED_HIGH_POTENTIAL",
        "PARTIALLY_VERIFIED",
        "VERIFIED",
    ]
    suspicious_ok = {("UNVERIFIED", "SUSPICIOUS"), ("PARTIALLY_VERIFIED", "SUSPICIOUS"), ("VERIFIED", "SUSPICIOUS")}
    if (prev, new) in suspicious_ok:
        return True
    try:
        ip, in_ = order.index(prev), order.index(new)
        return in_ >= ip or new == "SUSPICIOUS"
    except ValueError:
        return True


def warn_duplicate_confidence_inflation(
    incident_id: int,
    is_duplicate_text: bool,
    confidence_delta: float,
    report_count: int,
) -> None:
    if not is_duplicate_text or report_count < 2:
        return
    if confidence_delta > 0.25:
        _log.warning(
            "consistency incident=%s duplicate report large confidence jump +%.4f (reports=%s)",
            incident_id,
            confidence_delta,
            report_count,
        )
