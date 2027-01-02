"""Headless GTK privacy integration on Linux. No microphone or output stream."""
import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import handsfree
from backend.voice import native_audio
from resources import sample


@asynccontextmanager
async def synthetic(source):
    import numpy as np
    rng = np.random.default_rng(65)
    async def read():
        await asyncio.sleep(.08)
        return rng.normal(0, 150, 1280).astype("<i2").tobytes() if os.getenv("TEST_NOISE") else bytes(2560)
    yield read


async def main():
    print("Synthetic room noise" if os.getenv("TEST_NOISE") else "Digital silence")
    with tempfile.TemporaryDirectory() as directory:
        # Broadway is isolated behind a temporary Unix socket. No network listener.
        display = ":" + str(os.getpid() % 20000 + 500)
        daemon = await asyncio.create_subprocess_exec(
            "broadwayd", "--unixsocket=" + directory + "/display", display)
        try:
            await asyncio.sleep(.3)
            assert daemon.returncode is None
            handsfree.consent = Path(directory) / "test.json"
            with (patch.dict(os.environ, GDK_BACKEND="broadway", BROADWAY_DISPLAY=display,
                             JARVIS_TEST_NO_CAPTURE="0"), patch.object(native_audio, "microphone",synthetic)):
                try:
                    await handsfree.enable()
                    async with asyncio.timeout(10):
                        while not handsfree.capturing:
                            if handsfree.error:
                                raise AssertionError(handsfree.error)
                            await asyncio.sleep(.05)
                    assert handsfree.state == "STANDBY"
                    indicator = handsfree.indicator
                    pids = [os.getpid(), indicator.pid]
                    before = list(map(sample,pids))
                    start = time.monotonic()
                    await asyncio.sleep(8)
                    duration = time.monotonic()-start
                    for name, pid, old in zip(("Backend with detector", "GTK indicator"), pids, before):
                        now = sample(pid)
                        print(name, "RSS MiB",now[1], "CPU %", round(100*(now[0]-old[0])/duration,2))
                    assert handsfree.capturing and not handsfree.voice.worker
                    indicator.stdin.close()
                    await asyncio.wait_for(handsfree.worker, 5)
                    assert not handsfree.capturing and handsfree.state == "ERROR"
                    print("Indicator closed. Synthetic input was suspended.")
                finally:
                    await handsfree.disable()
        finally:
            if daemon.returncode is None:
                daemon.terminate()
                await daemon.wait()


if __name__ == "__main__":
    asyncio.run(main())
