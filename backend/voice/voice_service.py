"""One lazy, serial voice process. Exit on idle to release native model allocations."""
import asyncio
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from multiprocessing import get_context
import os

from backend.config.settings import settings
from backend.voice.audio_manager import AudioManager
from backend.voice.speech_to_text import SpeechToText
from backend.voice.text_to_speech import TextToSpeech
from backend.voice.wake_word import WakeWord

_speaker = None
_listener = None


def configure_worker():
    # Native math libraries otherwise start a thread for each logical CPU at import.
    os.environ.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="2")


def _recognize(audio):
    global _listener
    _listener = _listener or SpeechToText()
    path = audio.temporary_file()
    audio.reset()
    try:
        return _listener.transcribe(path)
    finally:
        path.unlink(missing_ok=True)


def _recognize_pcm(pcm, interrupt=False):
    global _listener
    _listener = _listener or SpeechToText()
    return _listener.pcm(pcm, interrupt)


def _synthesize(text, rate, volume):
    global _speaker
    from .playback import HINDI
    path = settings.hindi_model if HINDI.search(text) else settings.piper_model
    if not path:
        return None
    if not _speaker or _speaker.model != path:
        _speaker = TextToSpeech(path)
    return _speaker.synthesize(text, rate, volume)


class VoiceService:
    def __init__(self):
        self.wake_word = WakeWord()
        self.worker = None
        self.timer = None
        self.busy = asyncio.Lock()
        self.idle = settings.voice_idle

    def release(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.worker:
            self.worker.shutdown(wait=False, cancel_futures=True)
            self.worker = None

    async def _call(self, function, *args):
        async with self.busy:
            if self.timer:
                self.timer.cancel()
            if self.worker is None:
                self.worker = ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"),
                                                  initializer=configure_worker)
            loop = asyncio.get_running_loop()
            try:
                return await loop.run_in_executor(self.worker, function, *args)
            except BrokenProcessPool:
                self.release()
                raise
            finally:
                self.timer = loop.call_later(self.idle, self.release)

    async def transcribe(self, audio: AudioManager) -> dict:
        try:
            return await self._call(_recognize, audio)
        finally:
            audio.reset()

    @property
    def available(self):
        return TextToSpeech().available

    async def pcm(self, pcm, interrupt=False):
        return await self._call(_recognize_pcm, pcm, interrupt)

    async def synthesize(self, text, rate, volume):
        return await self._call(_synthesize, text, rate, volume)

    def status(self) -> dict:
        return {
            "tts_available": self.available,
            "wake_word_available": self.wake_word.available,
            "wake_word_reason": self.wake_word.reason,
            "wake_word_phrase": self.wake_word.phrase,
        }
