from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, overload

from groq import Groq

from app.core.settings import get_settings
from app.storage.models import IncidentRecord

_log = logging.getLogger("severity_service")

_SEVERITY_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}

_VERIFICATION_TO_MAX: dict[str, str] = {
    "UNVERIFIED": "LOW",
    "UNVERIFIED_HIGH_POTENTIAL": "MEDIUM",
    "PARTIALLY_VERIFIED": "HIGH",
    "VERIFIED": "HIGH",
    "ESCALATED_FOR_HUMAN_REVIEW": "MEDIUM",
    "SUSPICIOUS": "MEDIUM",
}

_client: Groq | None = None


def _groq_model_id() -> str:
    m = str(get_settings().get("groq_model") or "llama-3.3-70b-versatile").strip()
    return m or "llama-3.3-70b-versatile"


def reset_groq_client() -> None:
    """Test hook: clear cached Groq client after env/API key changes."""
    global _client
    _client = None


def _get_client() -> Groq | None:
    global _client
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        return None
    if _client is None:
        _client = Groq(api_key=key)
    return _client


def get_max_severity(verification_state: str) -> str:
    return _VERIFICATION_TO_MAX.get(verification_state, "LOW")


def _normalize_severity_token(raw: str | None) -> str | None:
    if raw is None:
        return None
    t = str(raw).strip().upper()
    if t in _SEVERITY_ORDER:
        return t
    return None


def _tier_rank(t: str) -> int:
    return _SEVERITY_ORDER.get(t.upper(), -1)


def _apply_cap(severity: str, max_severity: str) -> str:
    if _SEVERITY_ORDER.get(severity, 0) <= _SEVERITY_ORDER.get(max_severity, 2):
        return severity
    return max_severity


def build_severity_prompt(incident: dict[str, Any], max_severity: str) -> str:
    primary_type = incident.get("primary_type", "")
    affected_count = incident.get("affected_count", 0)
    report_count = incident.get("report_count", 0)
    confidence = incident.get("confidence", 0.0)
    verification_state = incident.get("verification_state", "")
    causal_chain = incident.get("causal_chain", [])
    modalities = incident.get("modalities", [])

    return (
        "You assess operational severity for an emergency / incident fusion record.\n"
        f"Hard cap: the incident severity MUST NOT exceed {max_severity} "
        "(allowed values ordered LOW < MEDIUM < HIGH; you must stay at or below the cap).\n"
        "Respond with ONLY a single JSON object, no markdown, no prose, no code fences.\n"
        'JSON schema: {"severity": "LOW"|"MEDIUM"|"HIGH", "reason": "<short explanation>"}\n\n'
        "Incident fields:\n"
        f"- primary_type: {primary_type!r}\n"
        f"- affected_count: {affected_count!r}\n"
        f"- report_count: {report_count!r}\n"
        f"- confidence: {confidence!r}\n"
        f"- verification_state: {verification_state!r}\n"
        f"- causal_chain: {causal_chain!r}\n"
        f"- modalities: {modalities!r}\n"
    )


def _incident_to_payload(incident: IncidentRecord | dict[str, Any]) -> dict[str, Any]:
    if isinstance(incident, IncidentRecord):
        return {
            "primary_type": incident.type,
            "affected_count": incident.affected_count,
            "report_count": len(incident.report_ids),
            "confidence": incident.confidence,
            "verification_state": incident.verification_state,
            "causal_chain": list(incident.causal_chain or []),
            "modalities": list(incident.modalities or []),
        }
    return {
        "primary_type": incident.get("primary_type", incident.get("type", "")),
        "affected_count": int(incident.get("affected_count", 0)),
        "report_count": int(
            incident.get("report_count", len(incident.get("report_ids", [])))
        ),
        "confidence": float(incident.get("confidence", 0.0)),
        "verification_state": str(incident.get("verification_state", "UNVERIFIED")),
        "causal_chain": list(incident.get("causal_chain") or []),
        "modalities": list(incident.get("modalities") or []),
    }


def _parse_json_object(text: str) -> dict[str, Any] | None:
    s = text.strip()
    if "```" in s:
        for block in s.split("```"):
            block = block.strip()
            if block.lower().startswith("json"):
                block = block[4:].lstrip()
            if block.startswith("{"):
                s = block
                break
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[\s\S]*\}", s)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def _set_severity_fields(
    incident: IncidentRecord | dict[str, Any],
    *,
    tier: str,
    reason: str,
    source: str,
) -> None:
    if isinstance(incident, IncidentRecord):
        incident.severity_tier = tier
        incident.severity_reason = reason
        incident.severity_source = source
        return
    incident["severity"] = tier
    incident["severity_reason"] = reason
    incident["severity_source"] = source


@overload
def compute_severity(incident: IncidentRecord) -> IncidentRecord: ...


@overload
def compute_severity(incident: dict[str, Any]) -> dict[str, Any]: ...


def compute_severity(
    incident: IncidentRecord | dict[str, Any],
) -> IncidentRecord | dict[str, Any]:
    """Hybrid severity: verification cap + Groq (once per call), Python re-cap. Sets severity_source."""
    settings = get_settings()
    force_fail = bool(settings.get("debug_force_llm_failure"))
    force_high = bool(settings.get("debug_force_high_severity"))

    payload = _incident_to_payload(incident)
    ver = str(payload.get("verification_state", "UNVERIFIED"))
    max_severity = get_max_severity(ver)
    prompt = build_severity_prompt(payload, max_severity)

    fallback_reason = "Fallback applied due to model failure"
    tier = max_severity
    reason = fallback_reason
    source = "fallback"
    proposed: str | None = None

    if force_fail:
        _log.info("DEBUG_FORCE_LLM_FAILURE: skipping Groq")
        tier = max_severity
        reason = fallback_reason
        source = "fallback"
    elif force_high:
        proposed = "HIGH"
        tier = _apply_cap("HIGH", max_severity)
        source = "capped" if _tier_rank("HIGH") > _tier_rank(tier) else "llm"
        reason = "DEBUG_FORCE_HIGH_SEVERITY: mock HIGH before verification cap"
        if source == "capped":
            reason = f"{reason}; capped to {tier}"
    else:
        client = _get_client()
        if client is None:
            _log.warning("GROQ_API_KEY missing; using capped fallback severity=%s", max_severity)
            tier = max_severity
            reason = fallback_reason
            source = "fallback"
        else:
            try:
                resp = client.chat.completions.create(
                    model=_groq_model_id(),
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0,
                )
                content = (resp.choices[0].message.content or "").strip()
                parsed = _parse_json_object(content)
                if not parsed:
                    raise ValueError("no json")
                raw_sev = _normalize_severity_token(parsed.get("severity"))
                raw_reason = parsed.get("reason")
                if raw_sev is None:
                    raise ValueError("bad severity")
                proposed = raw_sev
                tier = _apply_cap(raw_sev, max_severity)
                if _tier_rank(raw_sev) > _tier_rank(tier):
                    source = "capped"
                else:
                    source = "llm"
                if isinstance(raw_reason, str) and raw_reason.strip():
                    reason = raw_reason.strip()
                else:
                    reason = "Model returned empty reason; cap applied."
            except Exception as exc:
                _log.warning("Groq severity failed: %s", exc, exc_info=_log.isEnabledFor(logging.DEBUG))
                tier = max_severity
                reason = fallback_reason
                source = "fallback"

    tier = _normalize_severity_token(tier) or max_severity
    tier = _apply_cap(tier, max_severity)
    if proposed and source == "llm" and _tier_rank(proposed) > _tier_rank(tier):
        source = "capped"

    _set_severity_fields(incident, tier=tier, reason=reason, source=source)

    if isinstance(incident, IncidentRecord):
        return incident
    return incident
