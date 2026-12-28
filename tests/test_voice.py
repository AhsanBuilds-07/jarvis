import asyncio
import json
import unittest

from app import events, voice_service
from backend.commands.command_handler import CommandHandler
from backend.voice.audio_manager import AudioManager
from starlette.websockets import WebSocketDisconnect


class FakeSocket:
    def __init__(self, payload):
        self.payload = payload
        self.sent = []
        self.used = False

    async def accept(self):
        return None

    async def send_json(self, payload):
        self.sent.append(payload)

    async def receive(self):
        if not self.used:
            self.used = True
            return {"type": "websocket.receive", "text": json.dumps(self.payload)}
        raise WebSocketDisconnect()


class VoiceTests(unittest.TestCase):
    def test_english_and_hinglish_commands(self):
        handler = CommandHandler()
        self.assertIn("time", handler.handle("What time is it?").response)
        self.assertIn("RAM usage", handler.handle("RAM kitni use ho rahi hai?").response)
        task = handler.handle("Ek task add karo Revise Python")
        self.assertEqual(task.action, "add_task")
        self.assertEqual(task.task, "revise python")

    def test_audio_manager_enforces_size(self):
        audio = AudioManager()
        audio.append(b"abc")
        with self.assertRaises(ValueError):
            audio.append(b"x" * (10 * 1024 * 1024))

    def test_websocket_command_events(self):
        socket = FakeSocket({"type": "command", "command": "help", "tasks": []})
        asyncio.run(events(socket))
        event_types = [event["type"] for event in socket.sent]
        self.assertEqual(event_types[:4], ["connected", "voice_status", "command_ack", "response"])
        self.assertIn("metrics", event_types)

    def test_wake_word_is_explicitly_not_claimed(self):
        status = voice_service.status()
        self.assertFalse(status["wake_word_available"])
        self.assertTrue(status["wake_word_reason"])


if __name__ == "__main__":
    unittest.main()
