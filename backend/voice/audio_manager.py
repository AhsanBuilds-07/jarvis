"""Bounded temporary audio handling for browser-uploaded voice clips."""

import tempfile
from pathlib import Path

from backend.config.settings import settings


class AudioManager:
    def __init__(self):
        self._buffer = bytearray()

    def reset(self) -> None:
        self._buffer.clear()

    def append(self, data: bytes) -> None:
        if len(self._buffer) + len(data) > settings.max_audio_bytes:
            raise ValueError("Audio clip is too large. Please speak for a shorter time.")
        self._buffer.extend(data)

    def temporary_file(self, suffix: str = ".webm") -> Path:
        handle = tempfile.NamedTemporaryFile(prefix="jarvis-", suffix=suffix, delete=False)
        path = Path(handle.name)
        handle.write(self._buffer)
        handle.close()
        return path
