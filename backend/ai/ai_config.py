"""Typed preferences shared by setup, the API and each socket."""
import os
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.config.settings import settings

OLLAMA = "http://127.0.0.1:11434"
DIRECT_4B = "qwen3:4b-q4_K_M"
USE_DIRECT_4B = os.getenv("JARVIS_AI_FAST_4B", "true").lower() in {"1", "true", "yes"}
THREADS = max(1, min(8, int(os.getenv("JARVIS_AI_THREADS", "6"))))
TIMEOUT = max(10, min(300, int(os.getenv("JARVIS_AI_TIMEOUT", "180"))))


def local_name(name: str) -> bool:
    return bool(
        isinstance(name, str)
        and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}(:[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63})?", name)
        and "cloud" not in name.lower()
    )


class Checked(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True, allow_inf_nan=False)


class Preferences(Checked):
    model: str = os.getenv("JARVIS_AI_MODEL", "qwen3:4b")
    context: Literal[2048, 4096, 8192] = int(os.getenv("JARVIS_AI_CONTEXT", "4096"))
    temperature: float = Field(default=0.5, ge=0, le=1)
    language: Literal["Auto", "English", "Hindi", "Hinglish"] = "Auto"
    length: Literal["Auto", "Brief", "Detailed"] = "Auto"
    personality: Literal["Professional", "Friendly", "Tutor"] = "Professional"
    thinking: bool = os.getenv("JARVIS_AI_THINKING", "false").lower() in {"1", "true", "yes"}

    @field_validator("model")
    @classmethod
    def validate_model(cls, name):
        if not local_name(name):
            raise ValueError("Use a local Ollama model name, e.g. qwen3:4b")
        return name if ":" in name else name + ":latest"


class VoiceOptions(Checked):
    enabled: bool = False
    rate: float = Field(default=settings.speech_rate, ge=0.6, le=1.4)
    volume: float = Field(default=settings.speech_volume, ge=0, le=1)
