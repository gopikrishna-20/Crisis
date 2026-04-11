from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.settings import get_settings as read_settings
from app.main import create_app
from app.services import severity_service
from app.services.verification import derive_verification_state
from app.storage.models import IncidentRecord


def _settings_with(**kwargs: bool) -> dict:
    base = dict(read_settings())
    base.update(kwargs)
    return base


@pytest.fixture
def mock_groq_success():
    """Returns a minimal Groq-style response with valid JSON content."""

    class _Msg:
        content = '{"severity": "LOW", "reason": "Controlled structural assessment for test."}'

    class _Choice:
        message = _Msg()

    class _Resp:
        choices = [_Choice()]

    return _Resp()


def test_llm_success_path_sets_llm_source(monkeypatch, mock_groq_success) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-used-directly")
    severity_service.reset_groq_client()
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_groq_success
    monkeypatch.setattr(severity_service, "_get_client", lambda: mock_client)
    monkeypatch.setattr(
        severity_service,
        "get_settings",
        lambda: _settings_with(debug_force_llm_failure=False, debug_force_high_severity=False),
    )

    inc = IncidentRecord(
        id=1,
        type="fire",
        lat=0.0,
        lon=0.0,
        report_ids=[1, 2],
        verification_state="PARTIALLY_VERIFIED",
    )
    out = severity_service.compute_severity(inc)
    assert out.severity_source == "llm"
    assert out.severity_reason is not None
    assert "Fallback applied due to model failure" not in (out.severity_reason or "")
    mock_client.chat.completions.create.assert_called_once()


def test_llm_failure_path_fallback(monkeypatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    severity_service.reset_groq_client()
    monkeypatch.setattr(severity_service, "_get_client", lambda: None)
    monkeypatch.setattr(
        severity_service,
        "get_settings",
        lambda: _settings_with(debug_force_llm_failure=False, debug_force_high_severity=False),
    )

    inc = IncidentRecord(
        id=2,
        type="fire",
        lat=0.0,
        lon=0.0,
        report_ids=[1],
        verification_state="UNVERIFIED",
    )
    out = severity_service.compute_severity(inc)
    assert out.severity_tier == "LOW"
    assert out.severity_reason == "Fallback applied due to model failure"
    assert out.severity_source == "fallback"


def test_debug_force_llm_failure_skips_model(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "would-be-used")
    severity_service.reset_groq_client()
    mock_client = MagicMock()
    monkeypatch.setattr(severity_service, "_get_client", lambda: mock_client)
    monkeypatch.setattr(
        severity_service,
        "get_settings",
        lambda: _settings_with(debug_force_llm_failure=True, debug_force_high_severity=False),
    )

    inc = IncidentRecord(
        id=3,
        type="fire",
        lat=0.0,
        lon=0.0,
        report_ids=[1],
        verification_state="UNVERIFIED",
    )
    out = severity_service.compute_severity(inc)
    assert out.severity_source == "fallback"
    assert out.severity_reason == "Fallback applied due to model failure"
    mock_client.chat.completions.create.assert_not_called()


def test_cap_enforcement_high_mock_capped_to_low(monkeypatch) -> None:
    monkeypatch.setattr(
        severity_service,
        "get_settings",
        lambda: _settings_with(debug_force_llm_failure=False, debug_force_high_severity=True),
    )

    inc = IncidentRecord(
        id=4,
        type="fire",
        lat=0.0,
        lon=0.0,
        report_ids=[1],
        verification_state="UNVERIFIED",
    )
    out = severity_service.compute_severity(inc)
    assert out.severity_tier == "LOW"
    assert out.severity_source == "capped"


def test_multi_report_escalation_progression() -> None:
    client = TestClient(create_app())
    base = datetime(2026, 4, 8, 10, 0, 0)
    lat, lon = 12.9716, 77.5946
    confidences: list[float] = []
    verifications: list[str] = []
    for i in range(3):
        r = client.post(
            "/api/reports/text",
            json={
                "report_text": f"Fire spreading in central market area, smoke visible, pass {i}.",
                "lat": lat + i * 0.0001,
                "lon": lon + i * 0.0001,
                "timestamp": (base + timedelta(minutes=3 * i)).isoformat(),
            },
        )
        assert r.status_code == 200
        body = r.json()
        confidences.append(body["confidence"])
        verifications.append(body["verification_state"])
    assert verifications[0] in ("UNVERIFIED", "UNVERIFIED_HIGH_POTENTIAL")
    for i in range(1, len(confidences)):
        assert confidences[i] + 1e-9 >= confidences[i - 1], "confidence should not decrease on merge progression"
    assert verifications[-1] in ("PARTIALLY_VERIFIED", "VERIFIED", "UNVERIFIED_HIGH_POTENTIAL")
    full = client.get("/api/debug/incidents")
    assert full.status_code == 200
    inc_full = full.json()[0]
    assert len(inc_full["confidence_history"]) >= 3
    assert len(inc_full["verification_history"]) >= 3
    assert len(inc_full["severity_history"]) >= 3


def test_conflict_suspicious_verification_unit() -> None:
    state, _ = derive_verification_state(
        report_count=2,
        confidence=0.6,
        agreement_score=0.55,
        causal_score=0.5,
        evidence_strength=0.6,
        type_consistency=0.5,
        avg_semantic_similarity=0.5,
        primary_types_seen={"fire", "accident"},
    )
    assert state == "SUSPICIOUS"


def test_conflicting_reports_api_does_not_spike_confidence() -> None:
    client = TestClient(create_app())
    base = datetime(2026, 4, 8, 11, 0, 0)
    lat, lon = 12.9716, 77.5946
    first = client.post(
        "/api/reports/text",
        json={
            "report_text": "Major fire in building, smoke everywhere.",
            "lat": lat,
            "lon": lon,
            "timestamp": base.isoformat(),
        },
    )
    assert first.status_code == 200
    c0 = first.json()["confidence"]
    second = client.post(
        "/api/reports/text",
        json={
            "report_text": "Minor traffic accident on the same corner, bumper damage only.",
            "lat": lat + 0.0001,
            "lon": lon + 0.0001,
            "timestamp": (base + timedelta(minutes=4)).isoformat(),
        },
    )
    assert second.status_code == 200
    body = second.json()
    if body["merge_decision"] == "merged":
        assert body["verification_state"] == "SUSPICIOUS" or body["confidence"] <= c0 + 0.35
    else:
        pytest.skip("dedup did not merge conflicting narratives; unit test covers SUSPICIOUS path")


def test_duplicate_spam_bounded_confidence() -> None:
    client = TestClient(create_app())
    payload = {
        "report_text": "Duplicate smoke sighting near market gate number seven.",
        "lat": 12.9720,
        "lon": 77.5950,
        "timestamp": datetime(2026, 4, 8, 12, 0, 0).isoformat(),
    }
    confidences: list[float] = []
    for _ in range(4):
        r = client.post("/api/reports/text", json=payload)
        assert r.status_code == 200
        confidences.append(r.json()["confidence"])
    for i in range(1, len(confidences)):
        assert confidences[i] - confidences[i - 1] <= 0.35


def test_text_report_includes_observability_fields() -> None:
    client = TestClient(create_app())
    r = client.post(
        "/api/reports/text",
        json={
            "report_text": "Small fire in alley, one person hurt.",
            "lat": 12.9716,
            "lon": 77.5946,
            "timestamp": "2026-04-08T10:00:00",
        },
    )
    assert r.status_code == 200
    b = r.json()
    assert "fusion_trace" in b and b["fusion_trace"] is not None
    assert "decision" in b["fusion_trace"]
    assert b.get("processing_stage") == "final"
    assert b.get("validation_flags") is not None
    assert "processing_time_ms" in b and b["processing_time_ms"] is not None
    assert b.get("severity_source") is not None


def test_debug_incidents_full_route() -> None:
    client = TestClient(create_app())
    client.post(
        "/api/reports/text",
        json={
            "report_text": "Smoke rising from warehouse roof.",
            "lat": 12.9716,
            "lon": 77.5946,
            "timestamp": "2026-04-08T10:00:00",
        },
    )
    r = client.get("/api/debug/incidents")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert data
    row = data[0]
    assert "confidence_history" in row
    assert "last_fusion_trace" in row
