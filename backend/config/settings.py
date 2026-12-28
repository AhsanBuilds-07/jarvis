"""Small environment-driven settings surface for the voice service."""

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass


def _project_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    model_size: str = os.getenv("JARVIS_WHISPER_MODEL", "base")
    model_dir: Path = _project_path(os.getenv("JARVIS_MODEL_DIR", "models"))
    language: str | None = os.getenv("JARVIS_LANGUAGE") or None
    max_audio_bytes: int = int(os.getenv("JARVIS_MAX_AUDIO_BYTES", str(10 * 1024 * 1024)))
    piper_model: Path | None = (
        _project_path(os.environ["JARVIS_PIPER_MODEL"]) if os.getenv("JARVIS_PIPER_MODEL") else None
    )
    speech_rate: float = float(os.getenv("JARVIS_SPEECH_RATE", "1.0"))
    speech_volume: float = float(os.getenv("JARVIS_SPEECH_VOLUME", "1.0"))
    wake_word_enabled: bool = os.getenv("JARVIS_WAKE_WORD", "0").lower() in {"1", "true", "yes"}


settings = Settings()
