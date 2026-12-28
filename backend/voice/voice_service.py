"""Capture is browser-initiated. One worker serializes CPU transcription."""
import asyncio
from concurrent.futures import ThreadPoolExecutor

from backend.voice.audio_manager import AudioManager
from backend.voice.speech_to_text import SpeechToText
from backend.voice.text_to_speech import TextToSpeech
from backend.voice.wake_word import WakeWord


class VoiceService:
    def __init__(self):
        self.stt = SpeechToText()
        self.tts = TextToSpeech()
        self.wake_word = WakeWord()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper")

    def _transcribe(self, audio):
        path = audio.temporary_file()
        try:
            return self.stt.transcribe(path)
        finally:
            path.unlink(missing_ok=True)

    async def transcribe(self, audio: AudioManager) -> dict:
        return await asyncio.get_running_loop().run_in_executor(self.worker, self._transcribe, audio)

    def status(self) -> dict:
        return {
            "tts_available": self.tts.available,
            "wake_word_available": self.wake_word.available,
            "wake_word_reason": self.wake_word.reason,
            "wake_word_phrase": self.wake_word.phrase,
        }
