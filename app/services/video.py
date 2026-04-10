from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import logging
from pathlib import Path

import cv2  # type: ignore
import numpy as np
from PIL import Image

from app.services.vision import CLIPVisionService


@dataclass
class VideoProcessResult:
    primary_type: str
    secondary_signals: list[str]
    summary: str
    frame_count: int
    top_labels: list[tuple[str, float]]
    video_evidence: dict[str, int]


class VideoService:
    def __init__(self) -> None:
        self._logger = logging.getLogger("incident_video")

    def extract_frames(self, video_path: str) -> list[np.ndarray]:
        capture = cv2.VideoCapture(video_path)
        if not capture.isOpened():
            self._logger.warning("Unable to open video: %s", video_path)
            return []

        fps = capture.get(cv2.CAP_PROP_FPS)
        fps_int = int(fps) if fps and fps > 0 else 1
        frames: list[np.ndarray] = []
        frame_index = 0
        while capture.isOpened() and len(frames) < 8:
            success, frame = capture.read()
            if not success:
                break
            if frame_index % fps_int == 0:
                frames.append(frame)
            frame_index += 1
        capture.release()
        self._logger.info("Extracted %d frames (fps=%s)", len(frames), fps_int)
        return frames

    def remove_similar_frames(self, frames: list[np.ndarray]) -> list[np.ndarray]:
        if not frames:
            return []
        filtered = [frames[0]]
        threshold = 8.0
        for frame in frames[1:]:
            prev = filtered[-1]
            diff = cv2.absdiff(prev, frame)
            mean_diff = float(np.mean(diff))
            if mean_diff >= threshold:
                filtered.append(frame)
        self._logger.info("Frames after similarity filtering: %d", len(filtered))
        return filtered

    def process_video(self, video_path: str, vision_service: CLIPVisionService) -> VideoProcessResult:
        if not Path(video_path).exists():
            self._logger.warning("Video path does not exist: %s", video_path)
            return VideoProcessResult(
                primary_type="other",
                secondary_signals=[],
                summary="video content could not be classified",
                frame_count=0,
                top_labels=[],
                video_evidence={
                    "frame_count": 0,
                    "fire_frames": 0,
                    "explosion_frames": 0,
                    "accident_frames": 0,
                    "smoke_frames": 0,
                },
            )

        frames = self.extract_frames(video_path)
        frames = self.remove_similar_frames(frames)

        primary_types: list[str] = []
        secondary_signals: set[str] = set()
        top_confidences: list[float] = []
        label_votes: Counter[str] = Counter()
        fire_count = 0
        explosion_count = 0
        accident_count = 0
        smoke_count = 0

        for idx, frame in enumerate(frames):
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb)
            result = vision_service.classify_image(pil_image)
            self._logger.info("Frame %d labels: %s", idx, result.top_labels)
            primary_types.append(result.primary_type)
            secondary_signals.update(result.secondary_signals)
            if result.top_labels:
                top_label, top_conf = result.top_labels[0]
                label_votes[top_label] += 1
                top_confidences.append(top_conf)
            frame_labels = {label for label, _score in result.top_labels}
            mapped_signals = set(result.secondary_signals)
            if "vehicle collision" in frame_labels or "damaged vehicle" in frame_labels:
                mapped_signals.add("accident")
            if "blast damage" in frame_labels:
                mapped_signals.add("explosion")
            if "smoke" in frame_labels:
                mapped_signals.add("smoke")
            if "fire" in frame_labels:
                mapped_signals.add("fire")

            if result.primary_type == "fire" or "fire" in mapped_signals:
                fire_count += 1
            if result.primary_type == "explosion" or "explosion" in mapped_signals:
                explosion_count += 1
            if result.primary_type == "accident" or "accident" in mapped_signals:
                accident_count += 1
            if "smoke" in mapped_signals:
                smoke_count += 1

        type_counter = Counter(primary_types)
        total = max(1, len(primary_types))

        dominant_type = None
        for candidate, count in [
            ("fire", fire_count),
            ("explosion", explosion_count),
            ("accident", accident_count),
            ("smoke", smoke_count),
        ]:
            if count / total > 0.7:
                dominant_type = candidate
                break

        decision_reason = ""
        if dominant_type == "explosion" and fire_count == 0:
            primary_type = "explosion"
            decision_reason = (
                f"Selected primary_type=explosion due to strong dominance ({explosion_count}/{total} frames)"
            )
        elif dominant_type == "accident" and fire_count == 0:
            primary_type = "accident"
            decision_reason = f"Selected primary_type=accident due to strong dominance ({accident_count}/{total} frames)"
        elif fire_count / total >= 0.3 or (fire_count > 0 and explosion_count > 0):
            primary_type = "fire"
            decision_reason = (
                f"Selected primary_type=fire because fire appeared in {fire_count}/{total} frames "
                f"with explosion in {explosion_count}/{total} frames"
            )
            if explosion_count > 0:
                secondary_signals.add("explosion")
            if smoke_count > 0:
                secondary_signals.add("smoke")
        elif accident_count > fire_count and accident_count >= 1:
            primary_type = "accident"
            decision_reason = (
                f"Selected primary_type=accident ({accident_count}/{total} frames) with fire in {fire_count}/{total}"
            )
            if fire_count > 0:
                secondary_signals.add("fire")
            if smoke_count > 0:
                secondary_signals.add("smoke")
        else:
            primary_type = type_counter.most_common(1)[0][0] if primary_types else "other"
            decision_reason = f"Selected primary_type by majority fallback: {primary_type} (distribution={dict(type_counter)})"

        avg_top_conf = sum(top_confidences) / len(top_confidences) if top_confidences else 0.0
        top_labels = [(label, count / max(1, len(frames))) for label, count in label_votes.most_common(3)]
        secondary = sorted(set(signal for signal in secondary_signals if signal != primary_type))
        secondary_text = " and ".join(secondary) if secondary else "no additional signals"
        if primary_type == "fire" and "explosion" in secondary:
            summary = (
                f"video shows fire with explosion-related signals based on {len(frames)} frames "
                f"(avg confidence {avg_top_conf:.2f})"
            )
        elif primary_type == "accident" and secondary:
            summary = (
                f"video shows accident with possible {secondary_text} signals based on {len(frames)} frames "
                f"(avg confidence {avg_top_conf:.2f})"
            )
        elif primary_type == "explosion" and secondary:
            summary = (
                f"video shows explosion with secondary {secondary_text} signals based on {len(frames)} frames "
                f"(avg confidence {avg_top_conf:.2f})"
            )
        else:
            summary = (
                f"video shows {primary_type} with {secondary_text} based on {len(frames)} frames "
                f"(avg confidence {avg_top_conf:.2f})"
            )
        self._logger.info(
            "Video label distribution: fire=%d explosion=%d accident=%d smoke=%d total=%d",
            fire_count,
            explosion_count,
            accident_count,
            smoke_count,
            total,
        )
        self._logger.info("%s", decision_reason)
        self._logger.info("Aggregated primary_type=%s secondary=%s summary=%s", primary_type, secondary, summary)
        return VideoProcessResult(
            primary_type=primary_type,
            secondary_signals=secondary,
            summary=summary,
            frame_count=len(frames),
            top_labels=top_labels,
            video_evidence={
                "frame_count": len(frames),
                "fire_frames": fire_count,
                "explosion_frames": explosion_count,
                "accident_frames": accident_count,
                "smoke_frames": smoke_count,
            },
        )
