from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app.main import create_app
from app.services.dedup import DedupService, haversine_meters
from app.services.nlp import NLPService
from app.services.severity import SeverityService
from app.services.video import VideoProcessResult, VideoService
from app.services.vision import VisionResult
from app.storage.models import IncidentRecord
from tests.fixtures.synthetic_reports import clustered_fire_reports, non_matching_fire_report


def test_nlp_normalization_detection_and_affected_count() -> None:
    nlp = NLPService()
    text = "Smoke seen after blast near market, 2 injured."
    normalized = nlp.normalize_text(text)
    assert "smoke" in normalized and "blast" in normalized
    signals = nlp.detect_type_signals(normalized)
    assert signals.primary_type == "explosion"
    assert "fire" in signals.secondary_signals
    assert nlp.extract_affected_count(normalized) == 2
    assert nlp.extract_affected_count("blaze with several trapped people") == 3


def test_haversine_threshold_behavior() -> None:
    close_distance = haversine_meters(12.9716, 77.5946, 12.9720, 77.5949)
    far_distance = haversine_meters(12.9716, 77.5946, 12.9809, 77.6039)
    assert close_distance < 500
    assert far_distance > 500


def test_dedup_boundary_cases() -> None:
    dedup = DedupService()
    nlp = NLPService()
    base = datetime(2026, 4, 8, 10, 0, 0)
    incident = IncidentRecord(
        id=1,
        type="fire",
        lat=12.9716,
        lon=77.5946,
        report_ids=[1],
        first_seen=base,
        last_seen=base,
        affected_count=2,
    )

    merged = dedup.find_match(
        "Fire report", "fire", [], None, 12.9719, 77.5948, base + timedelta(minutes=9), [incident], {1: None}
    )
    assert merged.action == "merged"

    too_far = dedup.find_match(
        "Far report", "fire", [], None, 12.9809, 77.6039, base + timedelta(minutes=9), [incident], {1: None}
    )
    assert too_far.action == "new"
    assert "distance" in too_far.explanation

    too_old = dedup.find_match(
        "Old report", "fire", [], None, 12.9719, 77.5948, base + timedelta(minutes=20), [incident], {1: None}
    )
    assert too_old.action == "new"
    assert "time gap" in too_old.explanation


def test_semantic_fallback_allows_merge_on_type_mismatch() -> None:
    dedup = DedupService()
    nlp = NLPService()
    base = datetime(2026, 4, 8, 10, 0, 0)
    incident = IncidentRecord(
        id=2,
        type="accident",
        lat=12.9716,
        lon=77.5946,
        report_ids=[1],
        first_seen=base,
        last_seen=base,
        affected_count=1,
    )

    def fake_embedding(_: str) -> list[float]:
        return [1.0, 0.0, 0.0]

    decision = dedup.find_match(
        "Explosion-like wording",
        "explosion",
        [],
        [1.0, 0.0, 0.0],
        12.9717,
        77.5947,
        base + timedelta(minutes=4),
        [incident],
        {2: [1.0, 0.0, 0.0]},
    )
    assert decision.action == "merged"
    assert "semantic similarity" in decision.explanation


def test_severity_score_and_label() -> None:
    severity = SeverityService()
    score, label = severity.compute("fire", affected_count=2, report_count=1)
    assert score == 39.0
    assert label == "LOW"
    score_mid, label_mid = severity.compute("fire", affected_count=2, report_count=2)
    assert label_mid == "MEDIUM"
    score2, label2 = severity.compute("explosion", affected_count=20, report_count=2)
    assert score2 == 90.0
    assert label2 == "MEDIUM"
    _, label3 = severity.compute("explosion", affected_count=20, report_count=4)
    assert label3 == "HIGH"


def test_post_reports_text_merges_second_report() -> None:
    client = TestClient(create_app())
    reports = clustered_fire_reports()

    first = client.post("/api/reports/text", json=reports[0])
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["merge_decision"] == "new"
    incident_id = first_body["incident_id"]

    second = client.post("/api/reports/text", json=reports[1])
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["merge_decision"] == "merged"
    assert second_body["incident_id"] == incident_id
    assert "Merged into incident" in second_body["merge_explanation"]
    assert "severity" in second_body
    assert "confidence" in second_body
    assert 0.0 <= first_body["confidence"] <= 1.0
    assert 0.0 <= second_body["confidence"] <= 1.0

    incidents = client.get("/api/incidents")
    assert incidents.status_code == 200
    incident_list = incidents.json()
    assert len(incident_list) >= 1
    assert any(item["id"] == incident_id and len(item["report_ids"]) >= 2 for item in incident_list)


def test_post_reports_text_creates_new_when_far() -> None:
    client = TestClient(create_app())
    first_payload, _ = clustered_fire_reports()
    far_payload = non_matching_fire_report()

    first = client.post("/api/reports/text", json=first_payload)
    assert first.status_code == 200
    first_id = first.json()["incident_id"]

    second = client.post("/api/reports/text", json=far_payload)
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["merge_decision"] == "new"
    assert second_body["incident_id"] != first_id
    assert "Rejected incident" in second_body["merge_explanation"]


def test_smoke_merges_into_fire_incident() -> None:
    client = TestClient(create_app())
    first = client.post(
        "/api/reports/text",
        json={
            "report_text": "Fire in market with flames",
            "lat": 12.9716,
            "lon": 77.5946,
            "timestamp": "2026-04-08T10:00:00",
        },
    )
    assert first.status_code == 200
    second = client.post(
        "/api/reports/text",
        json={
            "report_text": "Smoke in market area",
            "lat": 12.9717,
            "lon": 77.5947,
            "timestamp": "2026-04-08T10:05:00",
        },
    )
    assert second.status_code == 200
    body = second.json()
    assert body["merge_decision"] == "merged"
    assert "primary type match" in body["merge_explanation"]


def test_blast_followed_by_fire_merges_with_secondary_signal_reason() -> None:
    client = TestClient(create_app())
    first = client.post(
        "/api/reports/text",
        json={
            "report_text": "Blast in industrial area with smoke",
            "lat": 12.9716,
            "lon": 77.5946,
            "timestamp": "2026-04-08T10:00:00",
        },
    )
    assert first.status_code == 200
    second = client.post(
        "/api/reports/text",
        json={
            "report_text": "Fire seen after explosion nearby",
            "lat": 12.9718,
            "lon": 77.5948,
            "timestamp": "2026-04-08T10:06:00",
        },
    )
    assert second.status_code == 200
    body = second.json()
    assert body["merge_decision"] == "merged"
    assert "secondary signal overlap" in body["merge_explanation"] or "primary type match" in body["merge_explanation"]


def test_embedding_similarity_reasonable_when_model_available() -> None:
    nlp = NLPService()
    e1 = nlp.generate_embedding(nlp.normalize_text("fire in market"))
    e2 = nlp.generate_embedding(nlp.normalize_text("blaze in market"))
    if e1 is None or e2 is None:
        pytest.skip("sentence-transformer model unavailable")
    similarity = DedupService._cosine_similarity(e1, e2)
    assert 0.7 <= similarity <= 0.95

    unrelated = nlp.generate_embedding(nlp.normalize_text("major road accident"))
    if unrelated is None:
        pytest.skip("sentence-transformer model unavailable")
    unrelated_similarity = DedupService._cosine_similarity(e1, unrelated)
    assert unrelated_similarity < 0.4


def test_embedding_debug_endpoint_returns_similarity_stats() -> None:
    client = TestClient(create_app())
    response = client.get("/api/debug/embedding-test")
    assert response.status_code == 200
    body = response.json()
    assert "similarities" in body
    assert "fire_vs_blaze" in body["similarities"]


def test_image_and_text_same_event_should_merge(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.vision import CLIPVisionService

    def fake_analyze(_: CLIPVisionService, __: bytes) -> VisionResult:
        return VisionResult(
            top_labels=[("fire", 0.91), ("smoke", 0.86), ("blast damage", 0.2)],
            primary_type="fire",
            secondary_signals=["fire"],
            summary_text="image shows fire and smoke in urban area",
        )

    monkeypatch.setattr(CLIPVisionService, "analyze_image_bytes", fake_analyze)

    client = TestClient(create_app())
    first = client.post(
        "/api/reports/text",
        json={
            "report_text": "fire in market and smoke",
            "lat": 12.9716,
            "lon": 77.5946,
            "timestamp": "2026-04-08T10:00:00",
        },
    )
    assert first.status_code == 200
    first_incident_id = first.json()["incident_id"]

    second = client.post(
        "/api/reports/image",
        data={"lat": "12.9717", "lon": "77.5947", "timestamp": "2026-04-08T10:03:00"},
        files={"image": ("incident.png", b"fake-image", "image/png")},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["merge_decision"] == "merged"
    assert second_body["incident_id"] == first_incident_id


def test_unrelated_image_should_create_new_incident(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.vision import CLIPVisionService

    def fake_analyze(_: CLIPVisionService, __: bytes) -> VisionResult:
        return VisionResult(
            top_labels=[("vehicle collision", 0.9), ("damaged vehicle", 0.85), ("crowd panic", 0.1)],
            primary_type="accident",
            secondary_signals=[],
            summary_text="image shows damaged vehicle and vehicle collision in urban area",
        )

    monkeypatch.setattr(CLIPVisionService, "analyze_image_bytes", fake_analyze)

    client = TestClient(create_app())
    first = client.post(
        "/api/reports/text",
        json={
            "report_text": "fire in market",
            "lat": 12.9716,
            "lon": 77.5946,
            "timestamp": "2026-04-08T10:00:00",
        },
    )
    assert first.status_code == 200
    first_incident_id = first.json()["incident_id"]

    second = client.post(
        "/api/reports/image",
        data={"lat": "12.9800", "lon": "77.6030", "timestamp": "2026-04-08T10:04:00"},
        files={"image": ("unrelated.png", b"fake-image-2", "image/png")},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["merge_decision"] == "new"
    assert second_body["incident_id"] != first_incident_id


def test_voice_endpoint_reuses_text_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.voice import WhisperVoiceService

    def fake_transcribe(_: WhisperVoiceService, __: str) -> str:
        return "Explosion reported in industrial area with visible damage"

    monkeypatch.setattr(WhisperVoiceService, "transcribe_audio", fake_transcribe)
    client = TestClient(create_app())

    voice_response = client.post(
        "/api/reports/voice",
        data={"lat": "13.0500", "lon": "80.2824", "timestamp": "2026-04-08T12:00:00"},
        files={"audio": ("sample.wav", b"fake-audio", "audio/wav")},
    )
    assert voice_response.status_code == 200
    voice_body = voice_response.json()
    assert voice_body["transcript"] == "Explosion reported in industrial area with visible damage"
    assert voice_body["merge_decision"] == "new"
    assert voice_body["confidence"] <= 0.6

    text_response = client.post(
        "/api/reports/text",
        json={
            "report_text": "Explosion reported in industrial area with visible damage",
            "lat": 13.05,
            "lon": 80.2824,
            "timestamp": "2026-04-08T12:02:00",
        },
    )
    assert text_response.status_code == 200
    text_body = text_response.json()
    assert text_body["merge_decision"] == "merged"
    assert text_body["incident_id"] == voice_body["incident_id"]


def test_video_endpoint_reuses_text_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_process_video(_: VideoService, __: str, ___) -> VideoProcessResult:
        return VideoProcessResult(
            primary_type="fire",
            secondary_signals=[],
            summary="video shows fire with smoke in urban area",
            frame_count=4,
            top_labels=[("fire", 0.9), ("smoke", 0.7)],
            video_evidence={"frame_count": 4, "fire_frames": 3, "explosion_frames": 1, "smoke_frames": 2},
        )

    monkeypatch.setattr(VideoService, "process_video", fake_process_video)
    client = TestClient(create_app())
    image_buf = BytesIO()
    Image.new("RGB", (8, 8), color=(255, 80, 10)).save(image_buf, format="PNG")

    video_response = client.post(
        "/api/reports/video",
        data={"lat": "13.0418", "lon": "80.2341", "timestamp": "2026-04-08T12:00:00"},
        files={"video_file": ("sample.mp4", b"fake-video", "video/mp4")},
    )
    assert video_response.status_code == 200
    video_body = video_response.json()
    assert video_body["merge_decision"] == "new"
    assert video_body["frame_count"] == 4
    assert video_body["video_evidence"]["fire_frames"] == 3
    assert "video" in video_body["modalities"]

    image_response = client.post(
        "/api/reports/image",
        data={"lat": "13.0418", "lon": "80.2341", "timestamp": "2026-04-08T12:02:00"},
        files={"image": ("incident.png", image_buf.getvalue(), "image/png")},
    )
    assert image_response.status_code == 200

    text_response = client.post(
        "/api/reports/text",
        json={
            "report_text": "Fire reported in T Nagar market with heavy smoke",
            "lat": 13.0418,
            "lon": 80.2341,
            "timestamp": "2026-04-08T12:04:00",
        },
    )
    assert text_response.status_code == 200
    text_body = text_response.json()
    assert text_body["incident_id"] == video_body["incident_id"]


def test_bulk_55_reports_consolidate_to_about_11_incidents() -> None:
    client = TestClient(create_app())
    base = datetime(2026, 4, 8, 12, 0, 0)

    # 11 spatial clusters, 5 near-duplicate reports each => 55 total reports.
    cluster_centers = [
        (12.9716, 77.5946, "fire"),
        (12.9760, 77.5990, "explosion"),
        (12.9680, 77.5905, "accident"),
        (12.9652, 77.6025, "collapse"),
        (12.9734, 77.5888, "power_outage"),
        (12.9790, 77.5962, "fire"),
        (12.9624, 77.5955, "explosion"),
        (12.9701, 77.6050, "accident"),
        (12.9671, 77.5844, "collapse"),
        (12.9750, 77.6070, "power_outage"),
        (12.9600, 77.5890, "fire"),
    ]

    templates = {
        "fire": "Blaze and smoke in warehouse, several affected.",
        "explosion": "Blast heard near factory, 2 injured.",
        "accident": "Vehicle collision on main road, 1 injured.",
        "collapse": "Building collapse reported, multiple trapped.",
        "power_outage": "Power outage in zone, many affected.",
    }

    for idx, (lat, lon, incident_type) in enumerate(cluster_centers):
        for j in range(5):
            payload = {
                "report_text": templates[incident_type],
                "lat": lat + (j * 0.00005),
                "lon": lon + (j * 0.00005),
                "timestamp": (base + timedelta(minutes=idx * 2 + j)).isoformat(),
            }
            response = client.post("/api/reports/text", json=payload)
            assert response.status_code == 200

    incidents_response = client.get("/api/incidents")
    assert incidents_response.status_code == 200
    incidents = incidents_response.json()
    assert 10 <= len(incidents) <= 11


def test_csv_dataset_consolidates_to_10_or_11_incidents_consistently() -> None:
    client = TestClient(create_app())
    csv_path = Path("data/crisisfusion_synthetic_dataset (1).csv")
    rows = []
    with csv_path.open("r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.readlines() if line.strip()]
    for line in lines[1:]:
        cluster_id, remainder = line.split(",", 1)
        report_text, lat, lon, timestamp = remainder.rsplit(",", 3)
        rows.append(
            {
                "cluster_id": cluster_id,
                "report_text": report_text,
                "lat": lat,
                "lon": lon,
                "timestamp": timestamp,
            }
        )

    for row in rows:
        response = client.post(
            "/api/reports/text",
            json={
                "report_text": row["report_text"],
                "lat": float(row["lat"]),
                "lon": float(row["lon"]),
                "timestamp": row["timestamp"],
            },
        )
        assert response.status_code == 200

    incidents = client.get("/api/incidents").json()
    assert 10 <= len(incidents) <= 11
