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
                    self._models.clear()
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

    def pcm(self, data: bytes, interrupt=False):
        """Private native clips are already mono 16 kHz. Keep them off disk."""
        import numpy as np
        audio = np.frombuffer(data, "<i2").astype(np.float32) / 32768.
        peak = float(np.abs(audio).max(initial=0))
        if peak < .001:
            return {"text": "", "uncertain": True}
        audio *= min(5., .88 / peak)
        # The native endpoint has already removed long stretches of silence.
        parts, info = self._model().transcribe(
            audio, language="en" if interrupt else settings.language, beam_size=2, temperature=0.,
            initial_prompt="Stop. Wait. Jarvis." if interrupt else None,
            hotwords=None if interrupt else settings.vocabulary or None, condition_on_previous_text=False,
            without_timestamps=True, max_new_tokens=160,
        )
        parts = list(parts)
        if not interrupt and info.language == "hi":
            # Automatic decoding of short Hindi commands often produces garbled
            # Latin transliteration. Ask the same model for native script.
            hindi, _ = self._model().transcribe(
                audio, language="hi", beam_size=3, temperature=0., without_timestamps=True,
                initial_prompt="नमस्ते अहसान। क्रोम, वी एस कोड, बैटरी, वॉल्यूम, ब्राइटनेस, यूट्यूब।",
                condition_on_previous_text=False, max_new_tokens=160,
            )
            parts = list(hindi)
        text = " ".join(part.text.strip() for part in parts).strip()
        uncertain = not text or (not interrupt and info.language not in {"en", "hi"}) or any(
            part.no_speech_prob > .65 or part.avg_logprob < -1.05 or part.compression_ratio > 2.4
            for part in parts
        )
        return {"text": text, "language": info.language, "uncertain": uncertain}
