"""Explicit, capability-aware wake-word status.

Continuous listening is never silently enabled. openWakeWord is only reported
as ready when its package and a configured compatible model are both present.
"""

from backend.config.settings import settings


class WakeWord:
    phrase = "Hey Jarvis"

    @property
    def available(self) -> bool:
        if not settings.wake_word_enabled:
            return False
        try:
            import openwakeword  # noqa: F401
        except ImportError:
            return False
        return False  # A compatible custom Jarvis model must be explicitly configured.

    @property
    def reason(self) -> str:
        if not settings.wake_word_enabled:
            return "Wake word is disabled. Push-to-talk is active."
        return "No compatible Hey Jarvis pretrained model is configured."
