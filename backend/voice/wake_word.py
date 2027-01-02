"""Streaming openWakeWord ONNX feature pipeline, 16 kHz mono signed PCM.

The window sizes and normalization follow dscripka/openWakeWord AudioFeatures.
See LICENSES.txt for upstream attribution and model terms.
"""
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
from importlib.util import find_spec
import os
from pathlib import Path
import time

from backend.config.settings import settings

WAKE_DIR = settings.model_dir / "wake"
FILES = {
    "melspectrogram.onnx": "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f",
    "embedding_model.onnx": "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f",
    "hey_jarvis_v0.1.onnx": "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb",
}
FRAME = 1280  # 80 ms
RATE = 16000
SILENCE = bytes(FRAME * 2)


@dataclass(frozen=True)
class Timing:
    threshold: float = float(os.getenv("JARVIS_WAKE_THRESHOLD", ".5"))
    cooldown: float = float(os.getenv("JARVIS_WAKE_COOLDOWN", "2"))
    silence: int = int(os.getenv("JARVIS_END_MS", "800"))
    initial: int = int(os.getenv("JARVIS_LISTEN_SECONDS", "8"))
    maximum: int = int(os.getenv("JARVIS_COMMAND_SECONDS", "30"))
    pre: int = int(os.getenv("JARVIS_PREROLL_MS", "500"))
    follow: int = int(os.getenv("JARVIS_FOLLOW_SECONDS", "12"))
    vad: float = float(os.getenv("JARVIS_VAD_THRESHOLD", ".45"))

    def __post_init__(self):
        if not (.1 <= self.threshold <= .99 and 1 <= self.cooldown <= 30 and
                320 <= self.silence <= 3000 and 2 <= self.initial <= 60 and
                3 <= self.maximum <= 60 and 160 <= self.pre <= 1600 and
                2 <= self.follow <= 90 and .15 <= self.vad <= .9):
            raise ValueError("Check voice thresholds and timeouts in .env")


def vad_path():
    spec = find_spec("faster_whisper")
    if not spec or not spec.origin:
        raise RuntimeError("Install faster-whisper from requirements.txt.")
    return Path(spec.origin).parent / "assets/silero_vad_v6.onnx"


def session(path):
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.log_severity_level = 3
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    opts.add_session_config_entry("session.inter_op.allow_spinning", "0")
    return ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])


class WakeWord:
    phrase = "Hey Jarvis"

    def __init__(self, timing=None):
        self.timing = timing or Timing()
        self.ready = False
        self.next_wake = 0
        self.score = 0.

    @property
    def available(self):
        return self.ready

    @property
    def reason(self):
        if self.ready:
            return "Offline Hey Jarvis model loaded."
        if not all((WAKE_DIR / f).is_file() for f in FILES):
            return "Missing wake models. Run ./setup_voice.sh."
        return "Hands-free off. Models are verified on activation."

    def load(self):
        import numpy as np
        for name, digest in FILES.items():
            path = WAKE_DIR / name
            if not path.is_file() or path.stat().st_size > 8_000_000 or sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError(f"Missing or damaged {name}. Run ./setup_voice.sh.")
        self.mel, self.encoder, self.detector = [session(WAKE_DIR / name) for name in FILES]
        self.raw = np.zeros((1, 480 + FRAME), np.float32)
        self.spec = np.ones((1, 76, 32, 1), np.float32)
        self.features = np.zeros((1, 16, 96), np.float32)
        # Warm every dependency on silence. No background samples enter Whisper.
        for _ in range(26):
            self.predict(bytes(FRAME * 2))
        self.silent = self.features.copy()
        self.silent_spec = self.spec.copy()
        self.empty = 26
        self.ready = True
        return self

    def reset(self):
        self.raw.fill(0)
        self.spec[:] = self.silent_spec
        self.empty = 26
        self.features[:] = self.silent
        self.score = 0.

    def predict(self, pcm):
        import numpy as np
        self.raw[0, :480] = self.raw[0, -480:]
        self.raw[0, 480:] = np.frombuffer(pcm, "<i2")
        power = self.mel.run(None, {"input": self.raw})[0]
        self.spec[0, :-8] = self.spec[0, 8:]
        self.spec[0, -8:, :, 0] = power[0, 0] * .1 + 2
        vector = self.encoder.run(None, {"input_1": self.spec})[0]
        self.features[0, :-1] = self.features[0, 1:]
        self.features[0, -1] = vector.ravel()
        self.score = float(self.detector.run(None, {"x.1": self.features})[0].item())
        return self.score

    def accept(self, score, now):
        if score >= self.timing.threshold and now >= self.next_wake:
            self.next_wake = now + self.timing.cooldown
            return True
        return False

    def detect(self, pcm):
        # Only skip identical all-zero windows, never quiet speech or room noise.
        if pcm == SILENCE:
            if self.empty >= 26:
                self.score = 0.
                return False
            self.empty += 1
        else:
            self.empty = 0
        return self.accept(self.predict(pcm), time.monotonic())


class Silero:
    """Stream the Silero v6 network already bundled with Faster-Whisper."""
    def __init__(self):
        import numpy as np
        self.net = session(vad_path())
        self.context = np.zeros((1, 576), np.float32)
        self.h = np.zeros((1, 1, 128), np.float32)
        self.c = self.h.copy()
        self.tail = b""

    def reset(self):
        self.context.fill(0)
        self.h.fill(0)
        self.c.fill(0)
        self.tail = b""

    def score(self, pcm):
        import numpy as np
        data = self.tail + pcm
        maximum = 0.
        while len(data) >= 1024:
            self.context[0, :64] = self.context[0, -64:]
            self.context[0, 64:] = np.frombuffer(data, "<i2", count=512) / 32768.
            output, self.h, self.c = self.net.run(None, {"input": self.context, "h": self.h, "c": self.c})
            maximum = max(maximum, float(output.item()))
            data = data[1024:]
        self.tail = data
        return maximum


class Endpoint:
    """Bounded pre-roll and speech hangover. Returns None, a completed clip, or b'' on timeout."""
    def __init__(self, timing, wait):
        self.cfg = timing
        self.wait = wait * 1000
        self.pre = deque(maxlen=(timing.pre + 79)//80)
        self.audio = bytearray()
        self.elapsed = self.quiet = self.voiced = 0

    def feed(self, pcm, probability):
        self.elapsed += 80
        speech = probability >= self.cfg.vad
        if not self.audio:
            self.pre.append(pcm)
            self.voiced = self.voiced + 1 if speech else 0
            if self.voiced < 2:
                return b"" if self.elapsed >= self.wait else None
            self.audio.extend(b"".join(self.pre))
            self.pre.clear()
        else:
            self.audio.extend(pcm)
        self.quiet = 0 if speech else self.quiet + 80
        if self.quiet >= self.cfg.silence or len(self.audio) >= self.cfg.maximum * RATE * 2:
            return bytes(self.audio[:self.cfg.maximum * RATE * 2])
        return None
