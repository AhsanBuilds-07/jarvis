"""Sentence queue for a single response. Send either Piper audio or local browser speech."""
import asyncio
import base64
import re

from backend.config.settings import settings

FENCE = re.compile(r"^\s*(?:```|~~~)")
HINDI = re.compile("[\u0900-\u097f]")


def plain(text):
    text = re.sub(r"!?(?:\[([^\]]*)\])\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+|<[^>]*>|`[^`]{60,}`", "", text)
    text = re.sub(r"^[\s>#+*-]+|[`*_~#|{}\[\]]", "", text)
    return " ".join(text.split())


class SpeechQueue:
    def __init__(self, tts, options, send, native=None):
        self.native = native
        self.tts, self.options, self.send = tts, options, send
        self.queue = asyncio.Queue(maxsize=17)  # 16 short utterances and an end marker
        self.remaining = 700 if options.enabled and options.volume else 0
        self.in_code = False
        self.worker = None

    def feed(self, piece):
        if not self.remaining:
            return
        for line in piece.splitlines():
            if FENCE.match(line):
                self.in_code = not self.in_code
                continue
            if self.in_code or line.startswith("    "):
                continue
            text = plain(line)
            if not text or len(text) > 320 or len(text) > self.remaining:
                continue
            if self.queue.qsize() >= self.queue.maxsize - 1:
                self.remaining = 0
                break
            self.remaining -= len(text)
            self.queue.put_nowait(text)
            if self.worker is None:
                self.worker = asyncio.create_task(self.play())

    async def play(self):
        while True:
            text = await self.queue.get()
            if text is None:
                return
            hindi = bool(HINDI.search(text))
            hindi_voice = settings.hindi_model.is_file()
            data = None
            if (hindi and hindi_voice) or (not hindi and self.tts.available):
                try:
                    data = await self.tts.synthesize(text, self.options.rate, self.options.volume)
                except Exception:
                    # Native synthesis can fail. No logging of private utterances.
                    pass
            if self.native:
                if data:
                    await self.native(data)
                else:
                    await self.send("audio_unavailable")
                continue
            await self.send("speaking_started")
            if data:
                await self.send("speech_audio", data=base64.b64encode(data).decode("ascii"), mime="audio/wav", text=text)
                data = None
            else:
                await self.send("speech_text", text=text)

    def finish(self):
        self.queue.put_nowait(None)
        self.remaining = 0

    async def stop(self):
        self.remaining = 0
        if self.worker:
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)
        while not self.queue.empty():
            self.queue.get_nowait()
