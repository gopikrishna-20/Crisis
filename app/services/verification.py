from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("incident_verification")


def derive_verification_state(
    *,
    report_count: int,
    confidence: float,
    agreement_score: float,
    causal_score: float,
    evidence_strength: float,
    type_consistency: float,
    avg_semantic_similarity: float,
    primary_types_seen: set[str],
    suspicious_flags: list[str] | None = None,
) -> tuple[str, list[str]]:
    """
    Derive verification_state from confidence, agreement, causal reasoning, and consistency signals.
    Returns (state, reasoning_steps).
    """
    reasons: list[str] = []
    flags = list(suspicious_flags or [])

    # --- Suspicious (highest priority) ---
    if report_count >= 2 and agreement_score < 0.3:
        flags.append("low_agreement_multi_report")
        reasons.append(f"agreement_score {agreement_score:.2f} < 0.3 with {report_count} reports")
    if report_count >= 2 and causal_score < 0.2:
        flags.append("weak_causal_alignment")
        reasons.append(f"causal_score {causal_score:.2f} < 0.2")
    if report_count >= 2 and type_consistency < 0.34:
        flags.append("type_inconsistency")
        reasons.append(f"type_consistency {type_consistency:.2f} suggests conflicting primary types")
    if report_count >= 2 and avg_semantic_similarity < 0.25:
        flags.append("semantic_conflict")
        reasons.append(f"avg semantic similarity {avg_semantic_similarity:.2f} is low across reports")
    if len(primary_types_seen) >= 3 and report_count >= 2:
        flags.append("divergent_primary_types")
        reasons.append(f"multiple divergent primary types: {sorted(primary_types_seen)}")

    modality_conflict = len(primary_types_seen.intersection({"fire", "accident", "explosion"})) >= 2 and report_count >= 2
    if modality_conflict:
        flags.append("cross_modal_type_tension")
        reasons.append("conflicting high-level incident families among reports")

    if flags:
        state = "SUSPICIOUS"
        logger.info("verification SUSPICIOUS flags=%s reasons=%s", flags, reasons)
        return state, reasons + flags

    # --- Progressive verification ---
    if report_count == 1:
        if evidence_strength >= 0.6:
            state = "UNVERIFIED_HIGH_POTENTIAL"
            reasons.append(f"single report, evidence_strength {evidence_strength:.2f} >= 0.6")
        else:
            state = "UNVERIFIED"
            reasons.append(f"single report, evidence_strength {evidence_strength:.2f}")
        logger.info("verification %s (report_count=1) %s", state, reasons)
        return state, reasons

    if report_count >= 3 and confidence >= 0.75:
        state = "VERIFIED"
        reasons.append(
            f"report_count={report_count}, confidence={confidence:.2f} (agreement={agreement_score:.2f}, causal={causal_score:.2f})"
        )
        logger.info("verification VERIFIED %s", reasons)
        return state, reasons

    if report_count >= 2 and agreement_score >= 0.5:
        state = "PARTIALLY_VERIFIED"
        reasons.append(f"report_count={report_count}, agreement_score={agreement_score:.2f}")
        logger.info("verification PARTIALLY_VERIFIED %s", reasons)
        return state, reasons

    state = "UNVERIFIED_HIGH_POTENTIAL" if confidence >= 0.55 else "UNVERIFIED"
    reasons.append(f"fallback: confidence={confidence:.2f}, agreement={agreement_score:.2f}")
    logger.info("verification %s %s", state, reasons)
    return state, reasons
