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


def flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name, str(default)).lower()
    if value not in {"0", "1", "true", "false", "yes", "no"}:
        raise ValueError(f"Invalid boolean for {name}")
    return value in {"1", "true", "yes"}


def _project_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    eco: bool = flag("JARVIS_ECO")
    model_size: str = os.getenv("JARVIS_WHISPER_MODEL", "base")
    model_dir: Path = _project_path(os.getenv("JARVIS_MODEL_DIR", "models"))
    language: str | None = os.getenv("JARVIS_LANGUAGE") or None
    max_audio_bytes: int = int(os.getenv("JARVIS_MAX_AUDIO_BYTES", str(10 * 1024 * 1024)))
    piper_model: Path | None = (
        _project_path(os.environ["JARVIS_PIPER_MODEL"]) if os.getenv("JARVIS_PIPER_MODEL") else None
    )
    voice_idle: int = int(os.getenv("JARVIS_WHISPER_IDLE", "25" if eco else "90"))
    speech_rate: float = float(os.getenv("JARVIS_SPEECH_RATE", "1.0"))
    speech_volume: float = float(os.getenv("JARVIS_SPEECH_VOLUME", "1.0"))
    wake_word_enabled: bool = flag("JARVIS_WAKE_WORD")

    def __post_init__(self):
        if not 1 <= self.max_audio_bytes <= 10 * 1024**2 or not 1 <= self.voice_idle <= 900:
            raise ValueError("Invalid audio limit or voice idle time")


settings = Settings()
