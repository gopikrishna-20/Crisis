from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

# Celery queue names (must match worker -Q)
HIGH_Q = "high_priority_queue"
MEDIUM_Q = "medium_priority_queue"
LOW_Q = "low_priority_queue"

STAGE1_MODALITY_QUEUE = {
    "text": HIGH_Q,
    "voice": HIGH_Q,
    "image": MEDIUM_Q,
    "video": LOW_Q,
}

KEYWORDS = ("fire", "explosion", "blast", "accident", "crash", "collapse", "flood", "smoke", "stampede")


def stage1_queue_for_modality(modality: str) -> str:
    return STAGE1_MODALITY_QUEUE.get(modality, MEDIUM_Q)


def stage1_metadata_hints(modality: str, payload: dict[str, Any]) -> dict[str, Any]:
    text_len = int(payload.get("text_length") or 0)
    file_size = int(payload.get("file_size_bytes") or 0)
    duration_sec = float(payload.get("duration_sec") or 0.0)
    return {
        "text_length": text_len,
        "file_size_bytes": file_size,
        "duration_sec": duration_sec,
        "modality": modality,
    }


def _text_keyword_score(text: str) -> float:
    if not text:
        return 0.0
    t = text.casefold()
    hits = sum(1 for k in KEYWORDS if k in t)
    return min(1.0, hits * 0.25)


def _text_clarity_score(text: str) -> float:
    if not text or len(text) < 8:
        return 0.0
    words = re.findall(r"\w+", text)
    if len(words) < 2:
        return 0.2
    unique_ratio = len(set(words)) / max(1, len(words))
    length_factor = min(1.0, len(text) / 200.0)
    return min(1.0, 0.3 + unique_ratio * 0.35 + length_factor * 0.35)


def run_stage2_lightweight(
    modality: str,
    payload: dict[str, Any],
    *,
    nlp_normalize,
    vision_classify_bytes=None,
    voice_transcribe_path=None,
    video_sample_classify=None,
) -> dict[str, Any]:
    """
    Fast triage: no full fusion. Returns partial signals for status.partial and priority tuning.
    """
    partial: dict[str, Any] = {"stage": "stage2_lightweight", "modality": modality}
    signal_strength = 0.0
    confidence_estimate = 0.0
    richness = 0.0

    if modality == "text":
        raw = str(payload.get("report_text") or "")
        norm = nlp_normalize(raw) if nlp_normalize else raw.casefold()
        kw = _text_keyword_score(norm)
        clarity = _text_clarity_score(norm)
        signal_strength = kw
        confidence_estimate = min(1.0, 0.2 + kw * 0.5 + clarity * 0.3)
        richness = min(1.0, len(raw) / 120.0)
        partial["keywords_detected"] = [k for k in KEYWORDS if k in norm]
        partial["clarity_score"] = round(clarity, 3)

    elif modality == "image":
        path = payload.get("file_path")
        if path and vision_classify_bytes and Path(path).exists():
            data = Path(path).read_bytes()
            try:
                from app.services.vision import CLIPVisionService

                if isinstance(vision_classify_bytes, CLIPVisionService):
                    vr = vision_classify_bytes.analyze_image_bytes(data)
                else:
                    vr = vision_classify_bytes(data)
                top = vr.top_labels[0] if vr.top_labels else ("unknown", 0.0)
                partial["quick_top_label"] = top[0]
                partial["quick_top_confidence"] = round(float(top[1]), 4)
                signal_strength = float(top[1])
                confidence_estimate = float(top[1])
                richness = min(1.0, len(data) / (512 * 1024))
            except Exception as exc:  # noqa: BLE001
                partial["quick_clip_error"] = str(exc)
        else:
            partial["quick_clip_skipped"] = True

    elif modality == "video":
        path = payload.get("file_path")
        if path and video_sample_classify and Path(path).exists():
            try:
                sample = video_sample_classify(path)
                partial["video_sample"] = sample
                signal_strength = float(sample.get("signal_strength", 0.0))
                confidence_estimate = float(sample.get("confidence_estimate", 0.0))
                richness = float(sample.get("richness", 0.0))
            except Exception as exc:  # noqa: BLE001
                partial["video_sample_error"] = str(exc)
        else:
            partial["video_sample_skipped"] = True

    elif modality == "voice":
        path = payload.get("file_path")
        if path and voice_transcribe_path and Path(path).exists():
            try:
                text = voice_transcribe_path(path)
                t = " ".join(text.split()).strip()[:500]
                norm = nlp_normalize(t) if nlp_normalize else t.casefold()
                kw = _text_keyword_score(norm)
                partial["quick_transcript_preview"] = t[:120]
                signal_strength = kw
                confidence_estimate = min(1.0, 0.15 + kw * 0.45 + _text_clarity_score(t) * 0.4)
                richness = min(1.0, len(t) / 80.0)
            except Exception as exc:  # noqa: BLE001
                partial["quick_voice_error"] = str(exc)
        else:
            partial["quick_voice_skipped"] = True

    priority_score = signal_strength + confidence_estimate + richness * 0.2
    partial["signal_strength"] = round(signal_strength, 4)
    partial["confidence_estimate"] = round(confidence_estimate, 4)
    partial["information_richness"] = round(richness, 4)
    partial["priority_score"] = round(priority_score, 4)
    return partial


def should_upgrade_queue(initial_queue: str, partial: dict[str, Any]) -> bool:
    if initial_queue == HIGH_Q:
        return False
    ps = float(partial.get("priority_score", 0.0))
    return ps >= 0.85

def target_queue_after_stage2(initial_queue: str, partial: dict[str, Any]) -> str:
    if should_upgrade_queue(initial_queue, partial):
        return HIGH_Q
    return initial_queue
