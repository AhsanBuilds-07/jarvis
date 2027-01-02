"""Optional Piper synthesis adapter.

The browser remains the safe fallback when no Piper voice model is configured.
"""

import io
import wave
from array import array
from threading import Lock

from backend.config.settings import settings


class TextToSpeech:
    def __init__(self, model=None):
        self.model = model or settings.piper_model
        self._voice = None
        self._lock = Lock()

    @property
    def available(self) -> bool:
        return bool(self.model and self.model.is_file() and self.model.with_suffix(".onnx.json").is_file())

    def _load(self):
        if self._voice is None and self.available:
            try:
                from piper_tts import PiperVoice
                from piper_tts.config import PiperConfig
                import onnxruntime as ort
                import json
            except ImportError:
                from piper import PiperVoice
                self._voice = PiperVoice.load(str(self.model))
            else:
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                options.inter_op_num_threads = 1
                options.add_session_config_entry("session.intra_op.allow_spinning", "0")
                with open(str(self.model) + ".json", encoding="utf-8") as handle:
                    config = PiperConfig.from_dict(json.load(handle))
                session = ort.InferenceSession(str(self.model), sess_options=options,
                                               providers=["CPUExecutionProvider"])
                self._voice = PiperVoice(config=config, session=session)
        return self._voice

    def synthesize(self, text: str, rate: float = 1.0, volume: float = 1.0) -> bytes | None:
        with self._lock:
            voice = self._load()
            if voice is None or not text:
                return None
            old_length = voice.config.length_scale
            voice.config.length_scale = 1 / max(0.5, min(2.0, rate))
            output = io.BytesIO()
            try:
                with wave.open(output, "wb") as wav_file:
                    if hasattr(voice, "synthesize_wav"):
                        voice.synthesize_wav(text, wav_file)
                    else:
                        voice.synthesize(text, wav_file)
            finally:
                voice.config.length_scale = old_length

        if volume == 1.0:
            return output.getvalue()
        with wave.open(io.BytesIO(output.getvalue()), "rb") as source:
            params = source.getparams()
            samples = array("h", source.readframes(source.getnframes()))
        gain = max(0.0, min(1.5, volume))
        samples = array("h", (max(-32768, min(32767, round(sample * gain))) for sample in samples))
        result = io.BytesIO()
        with wave.open(result, "wb") as target:
            target.setparams(params)
            target.writeframes(samples.tobytes())
        return result.getvalue()
