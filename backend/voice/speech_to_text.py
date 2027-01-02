"""Lazy Faster-Whisper speech-to-text adapter.

The model is created once per process and only when the first audio clip is
received. This keeps the dashboard light when voice is not enabled.
"""

from pathlib import Path
from threading import Lock

from backend.config.settings import settings


class VoiceDependencyError(RuntimeError):
    """Raised when optional offline voice dependencies are not installed."""


class SpeechToText:
    _models: dict[tuple[str, str], object] = {}
    _lock = Lock()

    def __init__(self, model_size: str | None = None):
        self.model_size = model_size or settings.model_size

    def _model(self):
        key = (self.model_size, str(settings.model_dir))
        if key not in self._models:
            with self._lock:
                if key not in self._models:
                    try:
                        from faster_whisper import WhisperModel
                    except ImportError as exc:
                        raise VoiceDependencyError(
                            "Faster-Whisper is not installed. Run pip install -r requirements.txt."
                        ) from exc
                    settings.model_dir.mkdir(parents=True, exist_ok=True)
                    self._models[key] = WhisperModel(
                        self.model_size,
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=2 if settings.eco else 4,
                        local_files_only=True,
                        download_root=str(settings.model_dir),
                    )
        return self._models[key]

    def transcribe(self, audio_path: Path) -> dict[str, str | None]:
        """Transcribe an audio file with VAD and return text plus detected language."""
        model = self._model()
        segments, info = model.transcribe(
            str(audio_path),
            language=settings.language,
            beam_size=1,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
            condition_on_previous_text=False,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        return {"text": text, "language": getattr(info, "language", None)}
