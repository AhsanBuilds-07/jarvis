"""Offline Phase 5 regression tests. No network, microphone or model download."""
import asyncio
import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import WebSocket
from pydantic import ValidationError

import app
from backend.ai import ollama_client
from backend.ai.ai_config import Preferences, effective
from backend.ai.conversation import Conversation
from backend.ai.prompt_manager import HINGLISH_STYLE
from backend.session import Request
from scripts import setup_ai
from socket_fixture import socket


class LocalModel(IsolatedAsyncioTestCase):
    async def test_settings_and_eco(self):
        for invalid in ({"keep_alive": -1}, {"keep_alive": 901}, {"keep_alive": True},
                        {"temperature": float("nan")}, {"eco_unload": 1}, {"context": "2048"},
                        {"model": "remote:cloud"}, {"base_url": "http://example.com"}):
            with self.assertRaises(ValidationError):
                Request(type="command", options=invalid)
        opts = Preferences(model="qwen3:4b", context=8192, thinking=True, keep_alive=60)
        low = effective(opts, True)
        self.assertEqual((low.model, low.context, low.thinking, low.keep_alive), ("qwen3:1.7b", 2048, False, 0))
        self.assertEqual(effective(opts, False), opts)
        self.assertEqual(effective(Preferences(eco_unload=False, keep_alive=42), True).keep_alive, 42)

    async def test_setup_only_selected(self):
        state = {"running": True, "ready": True, "required": True}
        with (patch.object(setup_ai, "Preferences", return_value=Preferences(model="qwen3:4b")),
              patch.object(ollama_client, "status", return_value=state),
              patch.object(ollama_client, "installed", return_value=True),
              patch.object(setup_ai.subprocess, "run") as run):
            await setup_ai.setup()
            run.assert_called_once_with([setup_ai.ROOT / "scripts/ollama.sh", "pull", "qwen3:4b"], check=True)

    async def test_pool_reused_and_closed(self):
        async with ollama_client.pool():
            async with ollama_client.client() as one, ollama_client.client() as two:
                self.assertIs(one, two)
                self.assertFalse(two.is_closed)
        self.assertTrue(one.is_closed)

    async def test_manual_unload_only_if_resident(self):
        loaded = []
        posts = []

        def handle(req):
            if req.url.path == "/api/ps":
                return httpx.Response(200, json={"models": loaded})
            self.assertEqual(req.url.path, "/api/generate")
            posts.append(json.loads(req.content))
            loaded.clear()
            return httpx.Response(200, json={"done": True})

        async with httpx.AsyncClient(base_url=ollama_client.OLLAMA, transport=httpx.MockTransport(handle)) as http:
            with patch.object(ollama_client, "_http", http):
                loaded.append({"name": "other:1"})
                await ollama_client.unload("test:1")
                self.assertFalse(posts)
                loaded.append({"name": "test:1"})
                self.assertIn("Unloaded", await ollama_client.unload("test:1"))
                self.assertEqual(posts, [{"model": "test:1", "keep_alive": 0, "stream": False}])

    async def test_unload_rechecks_selection_and_busy(self):
        gate = asyncio.Event()

        async def stream(payload):
            yield {"message": {"content": "Started.\n"}}
            await gate.wait()

        with patch.object(ollama_client, "stream", stream), patch.object(ollama_client, "unload", return_value="OK") as unload:
            async with socket() as ws:
                ws.send(type="command", command="Hi", id=4)
                await ws.until("ai_response_chunk")
                ws.send(type="ai_unload")
                self.assertIn("Wait", (await ws.until("ai_unload_result"))["message"])
                unload.assert_not_called()
                ws.send(type="ai_cancel", id=3)
                ws.send(type="ai_cancel", id=4)
                self.assertEqual((await ws.until("ai_cancelled"))["id"], 4)
                ws.send(type="quality", eco=False)
                ws.send(type="ai_unload", options={"model": "qwen3:1.7b"})
                self.assertEqual((await ws.until("ai_unload_result"))["message"], "OK")
                unload.assert_awaited_once_with("qwen3:1.7b")

    async def test_duplicate_ids_and_visible_stream(self):
        seen = []

        async def stream(payload):
            seen.append(payload)
            yield {"done": True, "message": {"content": "A reply."}}

        with patch.object(ollama_client, "stream", stream):
            async with socket() as ws:
                ws.send(type="quality", eco=True)
                ws.send(type="command", command="What is Python?", id=5, options={"model": "qwen3:4b"})
                self.assertEqual((await ws.until("ai_response_complete"))["id"], 5)
                ws.send(type="command", command="What is Python?", id=5)
                await ws.until("request_error")
                self.assertEqual(len(seen), 1)
                self.assertEqual(seen[0]["keep_alive"], 0)
                self.assertEqual(seen[0]["model"], "qwen3:1.7b")
                self.assertLessEqual(seen[0]["options"]["num_thread"], 4)
                self.assertEqual(seen[0]["options"]["num_ctx"], 2048)
                ws.send(type="quality", eco=False)
                ws.send(type="command", command="Ab mujhe ye Hinglish mein samjhao.", id=6, options={"keep_alive": 30})
                await ws.until("ai_response_complete")
                self.assertEqual(seen[1]["keep_alive"], 30)
                self.assertIn("Python", [m for m in seen[1]["messages"] if m["role"] == "user"][-1]["content"])
                self.assertIn(HINGLISH_STYLE[1], seen[1]["messages"])
                ws.send(type="command", command="Give me an example.", id=7)
                await ws.until("ai_response_complete")
                self.assertNotIn(HINGLISH_STYLE[1], seen[2]["messages"])
        with self.assertRaises(ValueError):
            Conversation().prepare("system", "a" * 3590, 2048, 512, False, HINGLISH_STYLE)

    async def test_reject_cross_origin_and_missing_origin(self):
        for origin in (None, b"https://example.com", b"http://localhost:8765"):
            headers = [(b"host", b"127.0.0.1:8765")]
            if origin:
                headers.append((b"origin", origin))
            send = AsyncMock()
            await app.events(WebSocket({"type": "websocket", "headers": headers}, AsyncMock(), send))
            self.assertEqual(send.await_args.args[0]["code"], 1008)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://127.0.0.1:8765") as http:
            self.assertEqual((await http.get("/metrics", headers={"origin": "https://example.com"})).status_code, 403)
            self.assertEqual((await http.get("/health")).status_code, 200)
