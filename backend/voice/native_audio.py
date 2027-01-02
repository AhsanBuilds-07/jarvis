"""Linux PulseAudio/PipeWire transport. No shell, recording files or default monitors."""
import asyncio
from contextlib import asynccontextmanager
import io
import json
import os
from pathlib import Path
import re
import wave

from backend.automation.common import run, executable, Unavailable
from .wake_word import FRAME


def devices():
    sources = []
    for item in json.loads(run("pactl", "--format=json", "list", "sources")):
        name = item["name"]
        if (name.endswith(".monitor") or item.get("properties", {}).get("device.class") == "monitor"
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,240}", name)):
            continue
        sources.append({"name": name, "label": item.get("description", name)[:140]})
    return dict(inputs=sources, default=run("pactl", "get-default-source"),
                output=run("pactl", "get-default-sink"))


def source_name(selected):
    info = devices()
    name = selected or info["default"]
    if name not in {item["name"] for item in info["inputs"]} or not info["output"]:
        raise Unavailable("Choose a connected microphone and audio output. Monitors are blocked.")
    return name


def unlocked():
    # Explicitly fail closed on missing desktop APIs or an unknown session.
    for service, path in (("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver"),
                          ("org.freedesktop.ScreenSaver", "/ScreenSaver")):
        try:
            result = run("busctl", "--user", "--auto-start=no", "call", service, path,
                         service, "GetActive", timeout=1)
            return result == "b false"
        except Unavailable:
            continue
    return False


def level(pcm):
    import numpy as np
    data = np.frombuffer(pcm, "<i2").astype(np.float32)
    return min(1., float(np.sqrt(np.mean(data * data))) / 5500), bool(np.abs(data).max() >= 32760)


@asynccontextmanager
async def process(*args, reader=False):
    child = await asyncio.create_subprocess_exec(
        *args, stdin=asyncio.subprocess.DEVNULL if reader else asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE if reader else asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL, limit=FRAME * 6,
        env={**os.environ, "LC_ALL": "C.UTF-8"})
    try:
        yield child
    finally:
        if child.returncode is None:
            try:
                child.terminate()
                await asyncio.wait_for(child.wait(), 1)
            except (TimeoutError, ProcessLookupError):
                if child.returncode is None:
                    child.kill()
                await child.wait()


@asynccontextmanager
async def microphone(source):
    async with process(executable("parec"), "--raw", "--device=" + source, "--format=s16le",
                       "--rate=16000", "--channels=1", "--latency-msec=60",
                       "--client-name=JARVIS hands-free", reader=True) as child:
        async def read():
            return await asyncio.wait_for(child.stdout.readexactly(FRAME * 2), 3)
        yield read


async def play(data, meter):
    with wave.open(io.BytesIO(data), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise Unavailable("Expected mono PCM from Piper.")
        rate = wav.getframerate()
        async with process(executable("pacat"), "--playback", "--raw", "--format=s16le",
                           "--rate=" + str(rate), "--channels=1", "--latency-msec=70",
                           "--client-name=JARVIS voice") as child:
            loop = asyncio.get_running_loop()
            end = loop.time()
            while pcm := wav.readframes(rate // 16):
                child.stdin.write(pcm)
                await child.stdin.drain()
                meter(level(pcm)[0])
                end += len(pcm) / (rate * 2)
                await asyncio.sleep(max(0., end - loop.time()))
            child.stdin.close()
            if await asyncio.wait_for(child.wait(), 3):
                raise Unavailable("Could not play audio. Check the default output.")


def chime(data):
    """Prefix an acknowledgement WAV with a quiet, single 80 ms signal."""
    import numpy as np
    out = io.BytesIO()
    with wave.open(io.BytesIO(data), "rb") as source, wave.open(out, "wb") as dest:
        dest.setparams(source.getparams())
        rate = source.getframerate()
        t = np.arange(int(rate * .08)) / rate
        signal = 2100 * np.sin(2 * np.pi * t * 740) * np.hanning(t.size)
        dest.writeframes(signal.astype("<i2").tobytes() + bytes(rate // 12))
        dest.writeframes(source.readframes(source.getnframes()))
    return out.getvalue()


def requires():
    missing = [tool for tool in ("parec", "pacat", "pactl", "busctl") if not executable(tool)]
    if not Path("/usr/bin/python3").is_file():
        missing.append("system Python")
    if missing:
        raise Unavailable("Missing desktop tools " + ", ".join(missing))
