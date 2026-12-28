import asyncio
import unittest
from unittest.mock import AsyncMock

from socket_fixture import socket

from app import voice_service
from backend.ai.ai_config import VoiceOptions
from backend.commands.command_handler import CommandHandler
from backend.voice.audio_manager import AudioManager
from backend.voice.playback import SpeechQueue, plain


class VoiceTests(unittest.TestCase):
    def test_english_and_hinglish_commands(self):
        handler = CommandHandler()
        self.assertIn("time", handler.handle("What time is it?").response)
        self.assertIn("RAM usage", handler.handle("RAM kitni use ho rahi hai?").response)
        task = handler.handle("Ek task add karo Revise Python")
        self.assertEqual(task.action, "add_task")
        self.assertEqual(task.task, "Revise Python")

    def test_audio_manager_enforces_size(self):
        audio = AudioManager()
        audio.append(b"abc")
        with self.assertRaises(ValueError):
            audio.append(b"x" * (10 * 1024 * 1024))

    def test_websocket_command_events(self):
        async def check():
            async with socket({"model": "qwen3:4b", "ready": False}) as ws:
                await ws.until("metrics")
                ws.send(type="command", command="help", tasks=[])
                await ws.until("response")
                kinds = [event["type"] for event in ws.seen]
                self.assertEqual(kinds[:2], ["connected", "voice_status"])
                self.assertLess(kinds.index("command_ack"), kinds.index("response"))
                self.assertIn("metrics", kinds)
        asyncio.run(check())

    def test_wake_word_is_explicitly_not_claimed(self):
        status = voice_service.status()
        self.assertFalse(status["wake_word_available"])
        self.assertTrue(status["wake_word_reason"])

    def test_speech_scrubbing_and_stop(self):
        async def check():
            tts = AsyncMock(available=False)
            send = AsyncMock()
            speech = SpeechQueue(tts, VoiceOptions(enabled=True), send)
            speech.feed("**Hello** Ahsan.")
            speech.feed("~~~python\n")
            speech.feed("print('long code')\n")
            speech.feed("~~~\n")
            await asyncio.sleep(.01)
            await speech.stop()
            speech.feed("More speech.")
            self.assertEqual(send.await_count, 2)
            send.assert_awaited_with("speech_text", text="Hello Ahsan.")
            self.assertEqual(plain("### **See** [docs](http://example.org)"), "See docs")
        asyncio.run(check())


if __name__ == "__main__":
    unittest.main()
