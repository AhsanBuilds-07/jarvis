"""Opt-in real-model test. Run against an otherwise idle local JARVIS and Ollama."""
import json
import time

import httpx
from websockets.sync.client import connect

BASE = "http://127.0.0.1:8765"
MODEL = "qwen3:1.7b"


def until(ws, expected):
    deadline = time.monotonic() + 90
    while True:
        event = json.loads(ws.recv(timeout=max(0, deadline - time.monotonic())))
        if event["type"] == expected:
            return event
        assert event["type"] not in {"request_error", "ai_error"}, event.get("message")


def main():
    with httpx.Client(trust_env=False) as http, connect(
        "ws://127.0.0.1:8765/ws", origin=BASE, proxy=None
    ) as ws:
        def resident():
            result = http.get("http://127.0.0.1:11434/api/ps")
            result.raise_for_status()
            return [m for m in result.json()["models"] if m["name"] == MODEL]

        def verify_released():
            for _ in range(20):
                if not resident():
                    return
                time.sleep(.5)
            raise AssertionError("Model remains resident")

        options = {"model": MODEL, "context": 2048, "length": "Brief", "keep_alive": 120}
        ws.send(json.dumps(dict(type="quality", eco=False, options=options)))
        ws.send(json.dumps(dict(type="command", id=1, command="What is Python?", options={"model": "missing-fixture:1"})))
        assert "missing" in until(ws, "ai_error")["message"].lower()
        ws.send(json.dumps(dict(type="command", id=2, command="What time is it?", options=options)))
        assert "time" in until(ws, "response")["text"]
        for number, mode in enumerate(("manual", "idle", "eco"), start=3):
            if mode == "eco":
                ws.send(json.dumps(dict(type="quality", eco=True, options=options)))
            opts = dict(options, keep_alive=3 if mode == "idle" else 120)
            ws.send(json.dumps(dict(type="command", id=number, options=opts, command="Reply with the single word Hello.")))
            event = until(ws, "ai_response_complete")
            assert event["id"] == number and event["timing"]["model"] == MODEL
            if mode != "eco":
                model, = resident()
                print("Resident MiB", round(model["size"] / 2**20, 1), "context", model.get("context_length"))
            if mode == "manual":
                ws.send(json.dumps(dict(type="ai_unload", options=options)))
                print(until(ws, "ai_unload_result")["message"])
            verify_released()
            print(mode, "release verified")


if __name__ == "__main__":
    main()
