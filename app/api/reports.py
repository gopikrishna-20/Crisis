from __future__ import annotations

from datetime import datetime
import os
import tempfile

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.schemas.report import SeverityOut, TextReportIn, TextReportOut, VideoReportOut, VoiceReportOut
from app.services.dedup import DedupService
from app.services.nlp import NLPService
from app.services.severity import SeverityService
from app.services.video import VideoService
from app.services.voice import WhisperVoiceService
from app.services.vision import CLIPVisionService
from app.storage.models import IncidentRecord, ReportRecord
from app.storage.repository import InMemoryRepository

def build_router(
    repo: InMemoryRepository,
    nlp: NLPService,
    dedup: DedupService,
    severity: SeverityService,
    vision: CLIPVisionService,
    voice: WhisperVoiceService,
    video: VideoService,
) -> APIRouter:
    router = APIRouter(prefix="/api/reports", tags=["reports"])

    def _build_incident_embeddings() -> dict[int, list[float] | None]:
        incident_embeddings: dict[int, list[float] | None] = {}
        for existing_incident in repo.list_incidents():
            report_embeddings = [
                r.embedding
                for r in repo.list_reports_for_incident(existing_incident.id)
                if r.embedding is not None and len(r.embedding) > 0
            ]
            if report_embeddings:
                dim = len(report_embeddings[0])
                mean = [0.0] * dim
                for vec in report_embeddings:
                    for i, value in enumerate(vec):
                        mean[i] += value
                count = float(len(report_embeddings))
                mean = [v / count for v in mean]
                norm = sum(v * v for v in mean) ** 0.5
                incident_embeddings[existing_incident.id] = [v / norm for v in mean] if norm > 0 else None
            else:
                incident_embeddings[existing_incident.id] = None
        return incident_embeddings

    def _build_incident_contexts() -> dict[int, dict]:
        contexts: dict[int, dict] = {}
        for incident in repo.list_incidents():
            reports = sorted(repo.list_reports_for_incident(incident.id), key=lambda r: r.timestamp)
            sources = sorted({r.source for r in reports})
            visual_labels: list[str] = []
            for report in reports:
                visual_labels.extend(report.visual_labels)
            latest_by_source = {}
            for report in reports:
                latest_by_source[report.source] = report
            contexts[incident.id] = {
                "sources": sources,
                "visual_labels": visual_labels,
                "latest_by_source": latest_by_source,
            }
        return contexts

    def _ingest_common(
        report_text: str,
        lat: float,
        lon: float,
        timestamp: datetime,
        forced_primary_type: str | None = None,
        forced_secondary_signals: list[str] | None = None,
        source: str = "text",
        visual_labels: list[tuple[str, float]] | None = None,
    ) -> TextReportOut:
        normalized = nlp.normalize_text(report_text)
        type_signals = nlp.detect_type_signals(normalized)
        incident_type = forced_primary_type or type_signals.primary_type
        secondary_signals = (
            forced_secondary_signals if forced_secondary_signals is not None else type_signals.secondary_signals
        )
        affected_count = nlp.extract_affected_count(normalized)
        embedding = nlp.generate_embedding(normalized)
        incident_embeddings = _build_incident_embeddings()
        incident_contexts = _build_incident_contexts()

        decision = dedup.find_match(
            report_text=report_text,
            incident_type=incident_type,
            secondary_signals=secondary_signals,
            embedding=embedding,
            lat=lat,
            lon=lon,
            timestamp=timestamp,
            incidents=repo.list_incidents(),
            incident_embeddings=incident_embeddings,
            incoming_source=source,
            incoming_visual_labels=visual_labels,
            incident_contexts=incident_contexts,
        )
        for trace_item in decision.trace or []:
            repo.add_dedup_trace(trace_item)

        report_id = repo.new_report_id()
        if decision.action == "merged" and decision.incident is not None:
            incident = decision.incident
            repo.recompute_incident_centroid(
                incident=incident,
                report=ReportRecord(
                    id=report_id,
                    raw_text=report_text,
                    normalized_text=normalized,
                    incident_type=incident_type,
                    primary_type=incident_type,
                    affected_count=affected_count,
                    lat=lat,
                    lon=lon,
                    timestamp=timestamp,
                    incident_id=incident.id,
                    source=source,
                    visual_labels=[f"{name}:{score:.3f}" for name, score in (visual_labels or [])],
                    secondary_signals=secondary_signals,
                    embedding=embedding,
                ),
            )
            incident.report_ids.append(report_id)
            incident.modalities = sorted(list(set(incident.modalities + [source])))
            incident.secondary_signals = list(dict.fromkeys(incident.secondary_signals + secondary_signals))
            incident.affected_count += affected_count
            if incident.type == incident_type:
                incident.type_match_count += 1
            incident.semantic_similarity_sum += decision.similarity
            incident.semantic_similarity_count += 1
            repo.update_incident_timestamps(incident, timestamp)
            repo.update_incident(incident)
        else:
            incident = IncidentRecord(
                id=repo.new_incident_id(),
                type=incident_type,
                lat=lat,
                lon=lon,
                report_ids=[report_id],
                modalities=[source],
                first_seen=timestamp,
                last_seen=timestamp,
                secondary_signals=secondary_signals,
                affected_count=affected_count,
                type_match_count=1,
                semantic_similarity_sum=1.0,
                semantic_similarity_count=1,
            )
            repo.add_incident(incident)

        report = ReportRecord(
            id=report_id,
            raw_text=report_text,
            normalized_text=normalized,
            incident_type=incident_type,
            primary_type=incident_type,
            affected_count=affected_count,
            lat=lat,
            lon=lon,
            timestamp=timestamp,
            incident_id=incident.id,
            source=source,
            visual_labels=[f"{name}:{score:.3f}" for name, score in (visual_labels or [])],
            secondary_signals=secondary_signals,
            embedding=embedding,
        )
        repo.add_report(report)

        incident.modalities = sorted(list(set(incident.modalities + [source])))

        score, label = severity.compute(
            incident_type=incident.type,
            affected_count=incident.affected_count,
            report_count=len(incident.report_ids),
        )
        report_count = len(incident.report_ids)
        type_consistency = incident.type_match_count / report_count if report_count > 0 else 0.0
        avg_similarity = (
            incident.semantic_similarity_sum / incident.semantic_similarity_count
            if incident.semantic_similarity_count > 0
            else 0.0
        )
        old_confidence = incident.confidence

        base_confidence = min(1.0, report_count * 0.2)
        modality_count = len(incident.modalities)
        modality_bonus = 0.0
        if modality_count == 2:
            modality_bonus = 0.2
        elif modality_count >= 3:
            modality_bonus = 0.3
        computed_confidence = base_confidence + modality_bonus + (avg_similarity * 0.3)
        if report_count == 1:
            computed_confidence = min(computed_confidence, 0.6)

        consistent_reports = report_count >= 3 and type_consistency >= 0.8 and avg_similarity >= 0.5
        if not consistent_reports:
            computed_confidence = min(computed_confidence, 0.95)
        else:
            computed_confidence = min(computed_confidence, 1.0)

        if decision.action == "merged":
            incident.confidence = max(old_confidence, computed_confidence)
        else:
            incident.confidence = computed_confidence
        if incident.confidence > 1.0:
            incident.confidence = 1.0

        selected_trace = None
        for trace_item in reversed(decision.trace or []):
            if trace_item.get("candidate_incident_id") == incident.id:
                selected_trace = trace_item
                break

        merge_explanation = decision.explanation
        if decision.action == "merged":
            context = incident_contexts.get(incident.id, {})
            latest = context.get("latest_by_source", {})
            voice_note = ""
            image_note = ""
            text_note = ""
            if "voice" in incident.modalities:
                voice_raw = latest.get("voice").raw_text if latest.get("voice") else report_text if source == "voice" else ""
                voice_note = f"voice reported: {voice_raw[:80]}"
            if "image" in incident.modalities:
                image_labels = []
                if source == "image":
                    image_labels = [name for name, _score in (visual_labels or [])]
                elif latest.get("image"):
                    image_labels = [item.split(":")[0] for item in latest.get("image").visual_labels]
                if image_labels:
                    image_note = f"image detected: {image_labels[0]}"
            if "text" in incident.modalities:
                text_raw = latest.get("text").normalized_text if latest.get("text") else normalized if source == "text" else ""
                text_note = f"text reported: {text_raw[:80]}"

            modality_bits = ", ".join([part for part in [voice_note, image_note, text_note] if part])
            distance = selected_trace["distance_meters"] if selected_trace else 0.0
            time_diff = selected_trace["time_difference_minutes"] if selected_trace else 0.0
            similarity = selected_trace["semantic_similarity"] if selected_trace else round(decision.similarity, 4)
            type_reasoning = "primary type match"
            if secondary_signals and incident.type in secondary_signals:
                type_reasoning = "secondary signal overlap"
            if modality_bits:
                merge_explanation = (
                    f"Merged into incident {incident.id}: {modality_bits}. "
                    f"Type reasoning: {type_reasoning}. "
                    f"Distance {distance}m, time difference {time_diff}min, semantic similarity {similarity}."
                )

        if len(incident.modalities) > 1:
            mods = incident.modalities
            modality_phrase = ", ".join(mods[:-1]) + f", and {mods[-1]}"
        else:
            modality_phrase = incident.modalities[0] if incident.modalities else source
        fusion_summary = (
            f"{incident.type.replace('_', ' ').title()} incident confirmed by "
            f"{modality_phrase} reports in the same area."
        )
        repo.apply_incident_severity(incident, score=score, label=label)

        return TextReportOut(
            normalized_report=normalized,
            incident_id=incident.id,
            merge_decision=decision.action,
            merge_explanation=merge_explanation,
            primary_type=incident_type,
            secondary_signals=secondary_signals,
            modalities=incident.modalities,
            fusion_summary=fusion_summary,
            confidence=incident.confidence,
            severity=SeverityOut(score=score, label=label),
        )

    @router.post("/text", response_model=TextReportOut)
    def ingest_text_report(payload: TextReportIn) -> TextReportOut:
        return _ingest_common(
            report_text=payload.report_text,
            lat=payload.lat,
            lon=payload.lon,
            timestamp=payload.timestamp,
            source="text",
        )

    @router.post("/image", response_model=TextReportOut)
    async def ingest_image_report(
        image: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        timestamp: str = Form(...),
    ) -> TextReportOut:
        try:
            parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="timestamp must be ISO format") from exc

        image_bytes = await image.read()
        if not image_bytes:
            raise HTTPException(status_code=400, detail="empty image")

        vision_result = vision.analyze_image_bytes(image_bytes)
        summary = vision_result.summary_text
        return _ingest_common(
            report_text=summary,
            lat=lat,
            lon=lon,
            timestamp=parsed_timestamp,
            forced_primary_type=vision_result.primary_type,
            forced_secondary_signals=vision_result.secondary_signals,
            source="image",
            visual_labels=vision_result.top_labels,
        )

    @router.post("/voice", response_model=VoiceReportOut)
    async def ingest_voice_report(
        audio: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        timestamp: str = Form(...),
    ) -> VoiceReportOut:
        try:
            parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="timestamp must be ISO format") from exc

        audio_bytes = await audio.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="empty audio")

        suffix = os.path.splitext(audio.filename or "audio.wav")[1] or ".wav"
        temp_file = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(audio_bytes)
                temp_file = tmp.name

            transcript = voice.transcribe_audio(temp_file)
        finally:
            if temp_file and os.path.exists(temp_file):
                os.unlink(temp_file)

        cleaned_transcript = " ".join(transcript.split()).strip()
        voice._logger.info("Cleaned transcript: %s", cleaned_transcript)
        if not cleaned_transcript:
            raise HTTPException(status_code=400, detail="could not transcribe audio")

        text_result = _ingest_common(
            report_text=cleaned_transcript,
            lat=lat,
            lon=lon,
            timestamp=parsed_timestamp,
            source="voice",
        )
        return VoiceReportOut(transcript=cleaned_transcript, **text_result.model_dump())

    @router.post("/video", response_model=VideoReportOut)
    async def ingest_video_report(
        video_file: UploadFile = File(...),
        lat: float = Form(...),
        lon: float = Form(...),
        timestamp: str = Form(...),
    ) -> VideoReportOut:
        try:
            parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="timestamp must be ISO format") from exc

        video_bytes = await video_file.read()
        if not video_bytes:
            raise HTTPException(status_code=400, detail="empty video")

        suffix = os.path.splitext(video_file.filename or "video.mp4")[1] or ".mp4"
        temp_file = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(video_bytes)
                temp_file = tmp.name

            video_result = video.process_video(temp_file, vision)
        finally:
            if temp_file and os.path.exists(temp_file):
                os.unlink(temp_file)

        text_result = _ingest_common(
            report_text=video_result.summary,
            lat=lat,
            lon=lon,
            timestamp=parsed_timestamp,
            forced_primary_type=video_result.primary_type,
            forced_secondary_signals=video_result.secondary_signals,
            source="video",
            visual_labels=video_result.top_labels,
        )
        return VideoReportOut(
            frame_count=video_result.frame_count,
            video_evidence=video_result.video_evidence,
            **text_result.model_dump(),
        )

    return router
