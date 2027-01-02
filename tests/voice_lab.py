"""Local synthetic checks with real weights. No microphone, output sink, or desktop change."""
import asyncio
import io
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2")
from app import handsfree as runtime
from backend.voice import native_audio
from backend.voice.dialogue import normalize
from backend.voice.wake_word import Silero, FRAME
from backend.automation.command_router import parse
from backend.config.settings import settings
from resources import sample


def decode(data):
    from faster_whisper.audio import decode_audio
    return (decode_audio(io.BytesIO(data)) * 32767).astype("<i2").tobytes()


def frames(clip):
    return [clip[i:i + 2560] for i in range(0, len(clip)-2559, 2560)]


def resource(label, pid, before, wall):
    seconds, rss = sample(pid)
    print(label, "MiB", before[1], "->", rss, "CPU % of one core", round(100*(seconds-before[0])/wall, 2))


async def main():
    print("Synthetic PCM, Whisper", settings.model_size)
    pid = os.getpid()
    voice = runtime.voice
    wake = voice.wake_word.load()
    vad = Silero()
    silence = bytes(FRAME*2)
    t = time.monotonic()
    base = sample(pid)
    for i in range(100):
        start = t + (i+1)*.08
        assert not wake.detect(silence)
        native_audio.level(silence)
        await asyncio.sleep(max(0, start-time.monotonic()))
    resource("FastAPI imports + wake/VAD, 8s silence", pid, base, time.monotonic()-t)
    phrases = ["Hey Jarvis.", "Hey Jarvis, open Chrome.", "Hey Jarvis, what time is it?",
               "How are you today?", "Open Chrome.", "What time is it?", "Please start the timer.",
               "Open Visual Studio Code.", "Set volume to forty percent.", "बैटरी कितनी है?", "वी एस कोड खोलो।"]
    samples = []
    for text in phrases:
        wav = await voice.synthesize(text, 1., 1.)
        assert wav, "Run ./setup_voice.sh first"
        samples.append(decode(wav))
    import numpy as np
    rng = np.random.default_rng(65)
    tests = []
    for noise in (0, 250):
        positive = negative = 0
        for idx, sample_audio in enumerate(samples):
            wake.reset()
            source = bytes(64000) + sample_audio + bytes(32000)
            if noise:
                data = np.frombuffer(source, "<i2").astype(float)
                source = np.clip(data+rng.normal(0,noise,len(data)), -32768,32767).astype("<i2").tobytes()
            score = max(wake.predict(frame) for frame in frames(source))
            if score >= wake.timing.threshold:
                if idx < 3:
                    positive += 1
                else:
                    negative += 1
        tests.append((positive,negative))
        print("Noise RMS", noise, "wake hits", positive, "/3 false activations", negative, "/",len(samples)-3)
    assert tests[0][0] >= 2 and not tests[0][1]

    worker = next(iter(voice.worker._processes))
    start = time.monotonic()
    before = sample(worker)
    matches = 0
    for index, expected in [(1, "open_app"), (4, "open_app"), (7, "open_app"), (8, "volume"), (9, "report"), (10, "open_app")]:
        then = time.monotonic()
        decoded = await voice.pcm(bytes(9600)+samples[index]+bytes(24000))
        ms = round((time.monotonic()-then)*1000)
        try:
            action = parse(normalize(decoded["text"]))[0]
            matches += int(action.kind == expected and not decoded["uncertain"])
        except Exception:
            pass
        print(phrases[index], "=>", decoded, ms,"ms")
    print("Recognized intent types", matches, "/6")
    resource("Active voice worker", worker, before, time.monotonic()-start)

    # Drive the same state machine as the native stream with synthesized input.
    # Mock all registered side effects. The Phase 5 time handler is read-only.
    runtime.enabled = runtime.capturing = True
    runtime.ready.set()
    runtime.standby()
    data = asyncio.Queue()
    played = []
    async def output(wav, meter):
        played.append(time.monotonic())
    async def feed(index):
        start = time.monotonic()
        for i, frame in enumerate(frames(bytes(64000)+samples[index]+bytes(32000))):
            await asyncio.sleep(max(0., start + (i+1)*.08 - time.monotonic()))
            await data.put(frame)
        return start + 2 + len(samples[index])/32000
    async def wait(state):
        async with asyncio.timeout(40):
            while runtime.state != state:
                if runtime.state == "ERROR":
                    raise AssertionError(runtime.error)
                await asyncio.sleep(.01)
    with (patch.object(native_audio, "play", output), patch("backend.session.brain.generate") as generate,
          patch.object(runtime.session.engine, "perform", return_value=None)):
        task = asyncio.create_task(runtime.frames(data.get, vad, silence))
        try:
            wake.next_wake = 0
            end = await feed(0)
            await wait("LISTENING")
            print("Wake-only acknowledgement", runtime.response, "end of clip to output ms", round((played[-1]-end)*1000))
            assert len(played) == 1
            await asyncio.sleep(.5)
            end = await feed(5)
            await wait("FOLLOW_UP")
            print("Follow-up", runtime.transcript, runtime.response, "end of clip to output ms", round((played[-1]-end)*1000))
            assert "time is" in runtime.response
            await asyncio.sleep(.5)
            runtime.standby()
            wake.next_wake = 0
            end = await feed(2)
            await wait("FOLLOW_UP")
            print("Combined", runtime.transcript, runtime.response, "end of clip to output ms", round((played[-1]-end)*1000))
            assert len(played) == 3 and "time is" in runtime.response
            generate.assert_not_called()
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    print("Native synthetic wake, acknowledgement, command, follow-up and inline utterance OK")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        runtime.voice.release()
