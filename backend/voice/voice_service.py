"""Orchestrates bounded audio input, transcription and response events."""

import asyncio
import base64
from pathlib import Path

from backend.commands.command_handler import CommandHandler
from backend.voice.audio_manager import AudioManager
from backend.voice.speech_to_text import SpeechToText
from backend.voice.text_to_speech import TextToSpeech
from backend.voice.wake_word import WakeWord


class VoiceService:
    def __init__(self):
        self.stt = SpeechToText()
        self.tts = TextToSpeech()
        self.wake_word = WakeWord()
        self.commands = CommandHandler()

    async def transcribe(self, audio: AudioManager, tasks: list[dict] | None = None) -> dict:
        path = audio.temporary_file()
        try:
            result = await asyncio.to_thread(self.stt.transcribe, path)
            text = str(result.get("text", "")).strip()
            response = self.commands.handle(text, tasks)
            return {
                "text": text,
                "language": result.get("language"),
                "response": response.response,
                "action": response.action,
                "task": response.task,
            }
        finally:
            path.unlink(missing_ok=True)

    def status(self) -> dict:
        return {
            "tts_available": self.tts.available,
            "wake_word_available": self.wake_word.available,
            "wake_word_reason": self.wake_word.reason,
            "wake_word_phrase": self.wake_word.phrase,
        }
