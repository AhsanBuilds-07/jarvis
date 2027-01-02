"""No live model or microphone needed. Exercise the ASGI handler and mock Ollama."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import ValidationError

from backend.ai import ollama_client
from backend.ai.conversation import Conversation
from backend.ai.intent_router import route
from backend.ai.output import Answer
from backend.ai.prompt_manager import language_cue
from backend.session import Request
from socket_fixture import socket


class Routing(unittest.TestCase):
    def test_intents(self):
        for question, category in [
            ("Hello Jarvis, who are you?", "conversation"),
            ("Explain Python decorators with an example.", "education"),
            ("Ab mujhe ye Hinglish mein samjhao.", "education"),
            ("What is my current RAM usage?", "system"),
            ("Add a task to learn PostgreSQL.", "task"),
            ("What tasks are pending?", "task"),
            ("Explain the previous Python concept again.", "education"),
            ("Write a simple binary search program.", "education"),
            ("Stop generating.", "voice"),
            ("What is the difference between aggregation and composition?", "education"),
            ("ज्वाइन क्या है?", "conversation"), ("मेरा रैम उपयोग कितना है?", "system"),
            ("Jarvis, mujhe normalization samjhao.", "education"),
            ("Ek task add karo Check date and time", "task"),
            ("Show my tasks", "task"), ("Jarvis kitna time hua hai?", "system"),
            ("Mere pending tasks batao", "task"), ("Stop speaking.", "voice"),
            ("Jarvis chup ho jao", "voice"), ("Aaj ki date kya hai?", "system"),
            ("Please run ls", "unsupported"), ("open Firefox", "unsupported"),
            ("Is my battery full?", "unsupported"), ("What is RAM?", "conversation"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(route(question).category, category)
        self.assertIn("Hinglish", language_cue("mujhe samjhao", "Auto", []))
        self.assertIn("देवनागरी", language_cue("समझाओ", "Auto", []))

    def test_validate(self):
        for bad in [{"model": "a:cloud"}, {"model": "https://host"}, {"context": 99999},
                    {"url": "http://localhost"}, {"temperature": -1}, {"thinking": "yes"}]:
            with self.assertRaises(ValidationError):
                Request(type="command", options=bad)
        with self.assertRaises(ValidationError):
            Request(type="command", command="a"*5000)
        with self.assertRaises(ValidationError):
            Request(type="command", tasks=[{"name": [], "done": "x"}])

    def test_budget(self):
        memory = Conversation()
        for number in range(30):
            memory.remember(str(number), "a"*600, 320, False)
        self.assertEqual(len(memory.turns), 10)
        messages, _ = memory.prepare("system", "current", 2048, 1024, False)
        self.assertEqual(messages[0]["content"], "system")
        self.assertEqual(messages[-3]["content"], "29")
        self.assertLess(len(messages), 10)
        with self.assertRaises(ValueError):
            memory.prepare("system", "अ"*3000, 2048, 512, False)

    def test_claims_and_thinking(self):
        output = Answer()
        parts = ["<thi", "nk>secret</th", "ink>Hello", " world.\n"]
        self.assertEqual("".join(piece for part in parts for piece in output.feed(part, False)), "Hello world.\n")
        with self.assertRaises(ollama_client.AIError):
            list(output.feed("Your RAM usage is 42%.", True))
        with self.assertRaises(ollama_client.AIError):
            list(Answer().feed("I have successfully opened the terminal.", True))


class AI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.payloads = []

        async def fake(payload):
            self.payloads.append(payload)
            yield {"message": {"thinking": "hidden_fixture_marker", "content": "<thi"}}
            yield {"message": {"content": "nk>hidden_fixture_marker</think>Python is useful.\n"}}
            yield {"message": {"content": "Try it."}, "done": True, "eval_count": 8, "eval_duration": 10**9}

        self.mock = patch("backend.ai.ollama_client.stream", fake)
        self.mock.start()
        self.addCleanup(self.mock.stop)

    async def test_stream_memory_regenerate_clear_disconnect(self):
        async with socket() as ws:
            for command in ["What is Python?", "What are its advantages?", "Give me an example."]:
                ws.send(type="command", command=command, options={"context": 2048, "thinking": False})
                event = await ws.until("ai_response_complete")
                self.assertEqual(event["timing"]["tokens_per_second"], 8)
            self.assertNotIn("hidden_fixture_marker", str(ws.seen) + str(self.payloads))
            self.assertEqual(sum(e["type"] == "ai_response_chunk" for e in ws.seen), 6)
            self.assertFalse(self.payloads[0]["think"])
            self.assertEqual(self.payloads[0]["options"]["num_ctx"], 2048)
            self.assertEqual(len(self.payloads[-1]["messages"]), 6)
            ws.send(type="regenerate", options={"context": 2048, "thinking": False})
            await ws.until("ai_response_complete")
            self.assertEqual(self.payloads[-1]["messages"], self.payloads[-2]["messages"])
            for kind in ["clear_chat", "new_chat"]:
                ws.send(type=kind)
                await ws.until("chat_cleared")
                ws.send(type="command", command="Hello!")
                await ws.until("ai_response_complete")
                self.assertEqual(len(self.payloads[-1]["messages"]), 2)
        async with socket() as other:
            other.send(type="regenerate")
            await other.until("ai_error")

    async def test_voice_uses_ai(self):
        with patch("app.voice_service.transcribe", new=AsyncMock(return_value={"text":"Explain Python"})):
            async with socket() as ws:
                ws.send(type="audio_start")
                await ws.until("listening_started")
                ws.input.put_nowait({"type":"websocket.receive","bytes":b"fake"})
                ws.send(type="audio_end")
                await ws.until("transcription")
                event = await ws.until("ai_response_complete")
                self.assertIn("voice_ms", event["timing"])
                self.assertIn("For speech", self.payloads[0]["messages"][0]["content"])

    async def test_cancel_and_busy(self):
        closed = asyncio.Event()

        async def slow(_):
            try:
                yield {"message": {"content": "Starting.\n"}}
                await asyncio.sleep(10)
            finally:
                closed.set()

        with patch("backend.ai.ollama_client.stream", slow):
            async with socket() as ws:
                ws.send(type="command", command="Hello")
                await ws.until("ai_response_chunk")
                ws.send(type="command", command="second")
                await ws.until("request_error")
                await ws.until("metrics")
                ws.send(type="ai_cancel")
                await ws.until("ai_cancelled")
                self.assertTrue(closed.is_set())
                ws.send(type="regenerate")
                await ws.until("ai_error")
                self.assertNotIn("ai_response_complete", str(ws.seen))

    async def test_unavailable_keeps_commands(self):
        for reason in ["missing model", "missing Ollama"]:
            async with socket(dict(model="qwen3:4b", ready=False, message=reason)) as ws:
                ws.send(type="command", command="What is Python?")
                self.assertEqual((await ws.until("ai_error"))["message"], reason)
                ws.send(type="command", command="system")
                self.assertIn("CPU", (await ws.until("response"))["text"])
                ws.send(type="command", command="add task Learn SQL")
                self.assertEqual((await ws.until("response"))["task"], "Learn SQL")
                ws.send(type="command", command="tasks", tasks=[{"name":"Learn SQL"}])
                self.assertIn("Learn SQL", (await ws.until("response"))["text"])
                ws.send(type="command", command="run an arbitrary script")
                self.assertIsNone((await ws.until("response"))["action"])
                ws.send(type="command", command="hi", options={"model":"remote:cloud"})
                await ws.until("request_error")
        self.assertFalse(self.payloads)

    async def test_real_client_with_mock_http(self):
        def respond(request):
            self.assertEqual(request.url.host, "127.0.0.1")
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models":[{"name":"local:1"},{"name":"bad:cloud"}]})
            if request.url.path == "/api/show":
                return httpx.Response(200, json={"thinking":{"values":[True]}})
            return httpx.Response(200, text=json.dumps({"message":{"content":"ok"},"done":True}) + "\n")
        def mock():
            return httpx.AsyncClient(base_url=ollama_client.OLLAMA, transport=httpx.MockTransport(respond))
        with patch.object(ollama_client, "client", mock):
            state = await ollama_client.status("local:1")
            self.assertEqual(state["models"], ["local:1"])
            self.assertTrue(state["required"])
            self.assertFalse((await ollama_client.status("other:1"))["ready"])

    async def test_direct_4b_and_required_thinking(self):
        state = dict(ready=True, model="qwen3:4b", required=True, thinking=False, direct_model="qwen3:4b-q4_K_M")
        async with socket(state) as ws:
            for enabled in (False, True):
                ws.send(type="command", command="Hi", options={"model": "qwen3:4b", "thinking": enabled})
                await ws.until("ai_response_complete")
                self.assertEqual(self.payloads[-1]["model"], "qwen3:4b" if enabled else state["direct_model"])
                self.assertEqual(self.payloads[-1]["think"], enabled)

    async def test_timeout_does_not_commit_history(self):
        async def blocked(_):
            await asyncio.sleep(10)
            yield {}
        with patch("backend.ai.ollama_client.stream", blocked), patch("backend.ai.ai_service.TIMEOUT", .05):
            async with socket() as ws:
                ws.send(type="command", command="Hi")
                error = await ws.until("ai_error")
                self.assertIn("timed out", error["message"])
                ws.send(type="regenerate")
                self.assertIn("No completed", (await ws.until("ai_error"))["message"])

    async def test_disconnect_closes_stream(self):
        released = asyncio.Event()

        async def blocked(_):
            try:
                yield {"message": {"content": "A partial answer.\n"}}
                await asyncio.sleep(10)
            finally:
                released.set()

        with patch("backend.ai.ollama_client.stream", blocked):
            async with socket() as ws:
                ws.send(type="command", command="Hi")
                await ws.until("ai_response_chunk")
        self.assertTrue(released.is_set())

    async def test_second_socket_can_use_local_commands(self):
        async def blocked(_):
            yield {"message": {"content": "Still working.\n"}}
            await asyncio.sleep(10)

        with patch("backend.ai.ollama_client.stream", blocked):
            async with socket() as one, socket() as two:
                one.send(type="command", command="Hi")
                await one.until("ai_response_chunk")
                two.send(type="command", command="Hi")
                self.assertIn("Another chat", (await two.until("ai_error"))["message"])
                two.send(type="command", command="date")
                self.assertIn("Today", (await two.until("response"))["text"])

    async def test_generation_error_event(self):
        async def broken(_):
            raise ollama_client.AIError("Try a shorter prompt.")
            yield {}
        with patch("backend.ai.ollama_client.stream", broken):
            async with socket() as ws:
                ws.send(type="command", command="Hi")
                self.assertIn("shorter", (await ws.until("ai_error"))["message"])


class Transport(unittest.IsolatedAsyncioTestCase):
    async def test_ndjson_and_remote_model(self):
        def respond(request):
            if request.url.path == "/api/chat":
                return httpx.Response(200, text='{"message":{"content":"Hi"}}\n{"done":true}\n')
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "alias:latest"}]})
            return httpx.Response(200, json={"remote_host": "https://example.org"})
        def client():
            return httpx.AsyncClient(base_url=ollama_client.OLLAMA, transport=httpx.MockTransport(respond))
        with patch.object(ollama_client, "client", client):
            result = await ollama_client.status("alias:latest")
            self.assertFalse(result["ready"])
            self.assertFalse(result["models"])
            events = [item async for item in ollama_client.stream({})]
            self.assertTrue(events[-1]["done"])
            self.assertEqual(len(events), 2)

    async def test_missing_service_and_timeout(self):
        def offline(request):
            raise httpx.ConnectTimeout("secret")
        def client():
            return httpx.AsyncClient(base_url=ollama_client.OLLAMA, transport=httpx.MockTransport(offline))
        with patch.object(ollama_client, "client", client), patch.object(ollama_client, "installed", return_value=False):
            result = await ollama_client.status("qwen3:4b")
            self.assertFalse(result["running"])
            self.assertIn("Install Ollama", result["message"])
            with self.assertRaisesRegex(ollama_client.AIError, "timed out"):
                await anext(ollama_client.stream({}))
