"""Typed preferences shared by setup, the API and each socket."""
import os
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.config.settings import flag, settings

OLLAMA = "http://127.0.0.1:11434"
DIRECT_4B = "qwen3:4b-q4_K_M"
USE_DIRECT_4B = flag("JARVIS_AI_FAST_4B", True)
THREADS = int(os.getenv("JARVIS_AI_THREADS", "6"))
TIMEOUT = int(os.getenv("JARVIS_AI_TIMEOUT", "180"))
MAX_TOKENS = int(os.getenv("JARVIS_AI_MAX_TOKENS", "512"))
if not (1 <= THREADS <= 8 and 10 <= TIMEOUT <= 300 and 128 <= MAX_TOKENS <= 2048):
    raise ValueError("Invalid AI thread, time or token limit")


def local_name(name: str) -> bool:
    return bool(
        isinstance(name, str)
        and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}(:[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63})?", name)
        and "cloud" not in name.lower()
    )


class Checked(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True, allow_inf_nan=False)


class Preferences(Checked):
    model: str = os.getenv("JARVIS_AI_MODEL", "qwen3:1.7b")
    context: Literal[2048, 4096, 8192] = int(os.getenv("JARVIS_AI_CONTEXT", "2048"))
    temperature: float = Field(default=float(os.getenv("JARVIS_AI_TEMPERATURE", "0.6")), ge=0, le=1)
    keep_alive: int = Field(default=int(os.getenv("JARVIS_AI_KEEP_ALIVE", "120")), ge=0, le=900)
    eco_unload: bool = True
    language: Literal["Auto", "English", "Hindi", "Hinglish"] = "Auto"
    length: Literal["Auto", "Brief", "Detailed"] = "Auto"
    personality: Literal["Professional", "Friendly", "Tutor"] = "Professional"
    thinking: bool = flag("JARVIS_AI_THINKING")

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


def effective(options, eco):
    """Never mutate the user's preferred model or keep duplicate histories."""
    if eco:
        return options.model_copy(update={"model": "qwen3:1.7b", "context": 2048, "thinking": False,
                                          "keep_alive": 0 if options.eco_unload else options.keep_alive})
    return options
