from __future__ import annotations

import logging
from pathlib import Path


class WhisperVoiceService:
    def __init__(self, model_name: str = "base") -> None:
        self._logger = logging.getLogger("incident_voice")
        self._model_name = model_name
        self._model = None
        self._load_attempted = False

    def _load(self) -> None:
        if self._load_attempted:
            return
        self._load_attempted = True
        try:
            import whisper  # type: ignore

            self._model = whisper.load_model(self._model_name)
            self._logger.info("Loaded whisper model: %s", self._model_name)
        except Exception:
            self._logger.exception("Failed to load whisper model")
            self._model = None

    def transcribe_audio(self, file_path: str) -> str:
        self._load()
        if self._model is None:
            return ""

        path = Path(file_path)
        if not path.exists():
            self._logger.warning("Audio file not found: %s", file_path)
            return ""

        result = self._model.transcribe(str(path), fp16=False)
        transcript = (result.get("text") or "").strip()
        self._logger.info("Raw transcript: %s", transcript)
        return transcript
