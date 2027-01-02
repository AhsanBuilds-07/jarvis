"""Opt-in Linux benchmark. Run on an idle dashboard without other clients."""
import json
import os
import statistics
import sys
import time
from pathlib import Path

import httpx
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASE = "http://127.0.0.1:8765"


def sample(pid):
    path = Path("/proc") / str(pid)
    fields = (path / "stat").read_text().rsplit(")", 1)[1].split()
    return ((int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"),
            round(int(fields[21]) * os.sysconf("SC_PAGE_SIZE") / 2**20, 2))


def cpu(label, pid, before, elapsed):
    after = sample(pid)
    print(label, "RSS MiB", before[1], "->", after[1],
          "CPU % of one core", round((after[0] - before[0])*100/elapsed, 2))


def backend():
    with httpx.Client(trust_env=False) as http, connect(
        "ws://127.0.0.1:8765/ws", origin=BASE, proxy=None
    ) as ws:
        pid = http.get(BASE + "/health").json()["pid"]
        print("phase", http.get(BASE + "/health").json()["phase"])
        daemon = next((int(p.name) for p in Path("/proc").glob("[0-9]*")
                       if (p / "comm").is_file() and (p / "comm").read_text().strip()=="ollama"), None)
        def loaded():
            return [item["name"] for item in http.get("http://127.0.0.1:11434/api/ps").json()["models"]]
        if daemon:
            initial = loaded()
            print("Ollama resident models at start", initial)
        time.sleep(1)
        start = time.monotonic()
        before = sample(pid)
        if daemon:
            engine = sample(daemon)
        time.sleep(8)
        cpu("Python idle", pid, before, time.monotonic()-start)
        if daemon:
            cpu("Ollama idle", daemon, engine, time.monotonic()-start)
        before = sample(pid)
        start = time.monotonic()
        request_id = 0
        for command in ["time", "What is my current RAM usage?"] + (["battery status"] if "--desktop" in sys.argv else []):
            times = []
            for _ in range(40):
                request_id += 1
                t = time.monotonic()
                ws.send(json.dumps(dict(type="command", command=command, id=request_id)))
                while True:
                    event = json.loads(ws.recv(timeout=5))
                    assert event["type"] not in {"ai_processing", "ai_error", "request_error"}, event["type"]
                    if event["type"] == "response":
                        break
                times.append((time.monotonic()-t)*1000)
            print(command, "median / p95 ms", round(statistics.median(times),2), round(sorted(times)[37],2))
        cpu("Python commands", pid, before, time.monotonic()-start)
        time.sleep(2)
        print("settled RSS MiB", sample(pid)[1])
        if daemon:
            final = loaded()
            print("Ollama resident models at end", final)
            assert set(final) <= set(initial), "Unexpected model load during deterministic requests"


def automation():
    """Incremental in-process RSS over the core imports, without launching desktop programs."""
    from backend.system_metrics import metrics
    from backend.ai import ai_service
    from backend.voice import voice_service
    from fastapi import FastAPI
    pid = os.getpid()
    before = sample(pid)
    from backend.automation.command_router import parse
    from backend.automation.registry import prepare, RULES
    print("RSS MiB before / after automation imports", before[1], sample(pid)[1])
    metrics()
    first = sample(pid)
    start = time.monotonic()
    for _ in range(1000):
        action, = parse("Show battery percentage")
        step = prepare(action)
        RULES[step.action.kind].handler(action)
    elapsed = time.monotonic() - start
    cpu("1000 battery actions", pid, first, elapsed)
    print("Mean cached dispatch ms", round(elapsed, 4))


def voice_cycle():
    """Use with JARVIS_WHISPER_IDLE=5 on the test server."""
    from backend.voice.text_to_speech import TextToSpeech
    pid = httpx.get(BASE + "/health", trust_env=False).json()["pid"]
    path = Path(f"/proc/{pid}/task/{pid}/children")
    def snapshot():
        # The small multiprocessing tracker may live until the server exits.
        children = [int(p) for p in path.read_text().split()
                    if (Path("/proc") / p / "comm").read_text().startswith("python")]
        print("Python server MiB", sample(pid)[1], "voice worker / tracker MiB", [sample(p)[1] for p in children])
        return children
    wav = TextToSpeech().synthesize("What time is it?")
    assert wav
    with connect("ws://127.0.0.1:8765/ws", origin=BASE, proxy=None) as ws:
        snapshot()
        ws.send(json.dumps(dict(type="audio_start", voice_options={"enabled": True})))
        ws.send(wav)
        ws.send(json.dumps(dict(type="audio_end")))
        while True:
            event = json.loads(ws.recv(timeout=20))
            assert event["type"] not in {"ai_processing", "voice_error", "speech_text", "ai_error"}
            if event["type"] == "speech_audio":
                break
        time.sleep(2)
        active = snapshot()
        time.sleep(6)
        assert len(snapshot()) < len(active), "Use JARVIS_WHISPER_IDLE=5 for this test"


def voice():
    from backend.voice.voice_service import configure_worker
    configure_worker()
    from backend.voice.text_to_speech import TextToSpeech
    from backend.voice.speech_to_text import SpeechToText
    pid = os.getpid()
    before = sample(pid)
    start = time.monotonic()
    if "--piper" in sys.argv:
        service = TextToSpeech()
        assert service.synthesize("How much memory is available?")
    else:
        import tempfile
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "synthetic.wav"
            subprocess.run([sys.executable, "-c",
                            "import sys; from backend.voice.text_to_speech import TextToSpeech; "
                            "sys.stdout.buffer.write(TextToSpeech().synthesize('What time is it?'))"],
                           stdout=wav.open("wb"), check=True)
            service = SpeechToText()
            start = time.monotonic()
            assert service.transcribe(wav)["text"]
    cpu("Standalone voice", pid, before, time.monotonic()-start)
    if hasattr(service, "release"):
        service.release()
        time.sleep(.5)
        print("Released RSS MiB",sample(pid)[1])


if __name__ == "__main__":
    if "--automation" in sys.argv:
        automation()
    elif "--voice-cycle" in sys.argv:
        voice_cycle()
    elif "--piper" in sys.argv or "--whisper" in sys.argv:
        voice()
    else:
        backend()
