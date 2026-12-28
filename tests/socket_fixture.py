"""Drive the real ASGI endpoint without TCP, microphones or a local Ollama."""
import asyncio
import json
from contextlib import asynccontextmanager
from unittest.mock import patch

from fastapi import WebSocket

from app import events

READY = {"ready": True, "model": "qwen3:4b", "thinking": True, "models": ["qwen3:4b"]}


class Client:
    def __init__(self):
        self.input = asyncio.Queue()
        self.output = asyncio.Queue()
        self.seen = []

    def send(self, **request):
        self.input.put_nowait({"type": "websocket.receive", "text": json.dumps(request)})

    async def until(self, kind):
        async with asyncio.timeout(3):
            while True:
                event = await self.output.get()
                if "text" not in event:
                    continue
                data = json.loads(event["text"])
                self.seen.append(data)
                if data["type"] == kind:
                    return data


@asynccontextmanager
async def socket(state=READY):
    client = Client()
    client.input.put_nowait({"type": "websocket.connect"})
    scope = {"type": "websocket", "headers": []}
    with patch("backend.ai.ollama_client.status", return_value=state):
        server = asyncio.create_task(events(WebSocket(scope, client.input.get, client.output.put)))
        try:
            await client.until("voice_status")
            yield client
        finally:
            client.input.put_nowait({"type": "websocket.disconnect"})
            await asyncio.wait_for(server, 2)
