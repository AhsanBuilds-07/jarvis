"""Explicit real-server smoke test. Uses synthetic speech, never a microphone."""
import asyncio
import json
import re
from pathlib import Path
import sys
from time import perf_counter

import httpx
import websockets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.voice.text_to_speech import TextToSpeech

PROMPTS = [
    "Hello Jarvis, who are you?",
    "Explain Python decorators with an example.",
    "Ab mujhe ye Hinglish mein samjhao.",
    "What is my current RAM usage?",
    "Add a task to learn PostgreSQL.",
    "What are my pending tasks?",
    "Explain my previous question in simpler words.",
    "Write a simple binary search program.",
    "Stop generating.",
    "Explain composition and aggregation.",
    "पाइथन क्या है? सरल हिंदी में समझाओ।",
]
BASE = "http://127.0.0.1:8765"
WS = "ws://127.0.0.1:8765/ws"


async def request(ws, number, tasks, wav=None):
    options = {"length": "Brief", "temperature": 0.5}
    if "--hybrid" in sys.argv:
        options["model"] = "qwen3:4b-q4_K_M"
    if "--light" in sys.argv:
        options["model"] = "qwen3:1.7b"
    started = perf_counter()
    if wav:
        await ws.send(json.dumps(dict(type="audio_start", id=number, options=options, voice_options={"enabled": True})))
        await ws.send(wav)
        await ws.send('{"type":"audio_end"}')
    else:
        await ws.send(json.dumps(dict(type="command", id=number, command=PROMPTS[number-1], tasks=tasks, options=options)))
    fragments = []
    metrics = []
    timing = {}
    heard = False
    complete = False
    while True:
        event = json.loads(await asyncio.wait_for(ws.recv(), 90))
        kind = event["type"]
        if kind == "metrics":
            metrics.append(event["data"])
        elif kind in ("ai_error", "request_error", "voice_error"):
            raise AssertionError(event["message"])
        elif kind == "transcription":
            assert "python" in event["text"].casefold(), event["text"]
        elif kind == "response":
            assert number in (4, 5, 6)
            if number == 4:
                assert "RAM usage" in event["text"]
            if number == 5:
                assert event["task"] == "learn PostgreSQL"
                tasks.append({"name": event["task"], "done": False})
            if number == 6:
                assert "PostgreSQL" in event["text"]
            print(number, "verified local command")
            return
        elif kind == "ai_response_chunk":
            fragments.append(event["text"])
        elif kind == "speech_audio":
            assert event["data"].startswith("UklG")
            heard = True
            print("first WAV after", round(perf_counter() - started, 2), "s")
            await ws.send('{"type":"speaking_stopped"}')
        elif kind == "ai_response_complete":
            complete = True
            timing = event["timing"]
        if complete and (heard or not wav):
            break
    answer = "".join(fragments).lower()
    assert answer and "<think" not in answer
    print(number, timing, len(fragments), "chunks", len(metrics), "metrics", answer[:140].replace("\n", " "))
    if number == 1:
        assert "jarvis" in answer
    if number == 2:
        assert "decorator" in answer and len(fragments) > 1
    if number == 3:
        # Check the generated explanation independently of any assistant opening.
        body = answer.removeprefix("bilkul! jab hum")
        assert "decorator" in body and re.search(r"\b(hai|ka|ko|ke|ek|mein|ki|toh|karte|hain)\b", body)
    if number == 7:
        assert "decorator" in answer
    if number == 8:
        assert "binary" in answer
    if number == 10:
        assert "aggregation" in answer and "composition" in answer
    if number == 11 and not wav:
        assert sum("\u0900" <= c <= "\u097f" for c in answer) >= 12
    return metrics


async def main():
    async with httpx.AsyncClient(trust_env=False) as http:
        state = (await http.get(BASE + "/ai/status")).json()
        print(state)
        assert state["ready"]
    tasks, samples, failures = [], [], []
    if "--voice-only" in sys.argv:
        wav = TextToSpeech().synthesize("What is the Python programming language?")
        assert wav
        async with websockets.connect(WS, origin=BASE, proxy=None, max_size=12_000_000) as ws:
            await request(ws, 12, [], wav)
        return
    async with websockets.connect(WS, origin=BASE, proxy=None, max_size=12_000_000) as ws:
        if "--identity" in sys.argv:
            await request(ws, 1, [])
            return
        for number in range(1, len(PROMPTS) + 1):
            if number == 9:
                await ws.send(json.dumps(dict(type="command", command="Explain sorting algorithms in detail.",
                                              options={"model": "qwen3:1.7b"} if "--light" in sys.argv else ({"model":"qwen3:4b-q4_K_M"} if "--hybrid" in sys.argv else {}))))
                while True:
                    progress = json.loads(await asyncio.wait_for(ws.recv(), 90))
                    if progress["type"] == "ai_response_start":
                        break
                    assert progress["type"] not in {"ai_error", "request_error"}, progress.get("message")
                start = perf_counter()
                await ws.send(json.dumps({"type": "command", "command": PROMPTS[8]}))
                while json.loads(await asyncio.wait_for(ws.recv(), 3))["type"] != "ai_cancelled":
                    pass
                print(number, "cancelled in", round((perf_counter() - start)*1000), "ms")
            else:
                try:
                    samples.extend(await request(ws, number, tasks) or [])
                except AssertionError as exc:
                    failures.append(number)
                    print("FAILED", number, str(exc))
        assert samples
        print("System-wide samples during generation", len(samples),
              {key: (min(m[key] for m in samples), max(m[key] for m in samples)) for key in ("cpu", "ram")})
    if "--voice" in sys.argv:
        wav = TextToSpeech().synthesize("What is the Python programming language?")
        assert wav, "Configure Piper first."
        async with websockets.connect(WS, origin=BASE, proxy=None, max_size=12_000_000) as ws:
            await request(ws, 12, [], wav)
    assert not failures, f"Check prompts {failures}"


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), 600))
