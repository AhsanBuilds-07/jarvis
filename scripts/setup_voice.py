"""Verify the local speech stack. No audio streams or activation during setup."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request

from backend.config.settings import ROOT, settings
from backend.voice import native_audio
from backend.voice.wake_word import FILES, WAKE_DIR, Silero, WakeWord

PIPER = {
    "en_US-lessac-medium": ("5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f",
                            "efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0"),
    "hi_IN-pratham-medium": ("169964b0871667f6793416d4b35e97357a68ba1ad01df8580c28048989ee7693",
                             "b68edd2cd7950dd436314013b7cd12e9699e5a3f6fe5af5af94294cf6aa7b9fd"),
}


def fetch(path, url, digest, check):
    if path.exists():
        with path.open("rb") as handle:
            import hashlib
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected contents in {path}. Move it aside and rerun setup.")
        return
    if check:
        raise ValueError(f"Missing {path}. Run ./setup_voice.sh.")
    path.parent.mkdir(parents=True, exist_ok=True)
    print("Downloading", path.name)
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        h = sha256()
        with urllib.request.urlopen(url, timeout=60) as stream:
            while part := stream.read(256 * 1024):
                h.update(part)
                tmp.write(part)
                if tmp.tell() > 100 * 1024**2:
                    raise ValueError("Unexpected download size.")
        if h.hexdigest() != digest:
            raise ValueError("Download failed verification. No model installed.")
        tmp.flush()
        os.link(tmp.name, path)


def setup(check):
    import onnxruntime
    from faster_whisper import WhisperModel
    from backend.voice.text_to_speech import TextToSpeech
    print("Python", sys.version.split()[0], "ONNX Runtime", onnxruntime.__version__)
    print("Personal use. openWakeWord models are CC BY-NC-SA 4.0. See LICENSES.txt for voice terms.")
    for name, digest in FILES.items():
        fetch(WAKE_DIR / name, "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/" + name,
              digest, check)
    WakeWord().load()
    Silero().score(bytes(2560))
    print("Hey Jarvis, mel spectrogram, embeddings and Silero VAD verified.")
    if settings.model_size not in ("base", "tiny", "small"):
        raise ValueError("Choose a multilingual Whisper model (tiny, base or small) in .env.")
    WhisperModel(settings.model_size, device="cpu", compute_type="int8", cpu_threads=2,
                 local_files_only=check, download_root=str(settings.model_dir))
    print("Whisper", settings.model_size, "CPU INT8 ready.")
    for name, (model, config) in PIPER.items():
        language, speaker, quality = name.split("-")
        path = settings.model_dir / "piper" / (name + ".onnx")
        url = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{language[:2]}/{language}/{speaker}/{quality}/{path.name}"
        fetch(path, url, model, check)
        fetch(Path(str(path) + ".json"), url + ".json", config, check)
    for path, phrase in [(settings.piper_model, "Ready."), (settings.hindi_model, "नमस्ते।")]:
        if not path or not TextToSpeech(path).synthesize(phrase):
            raise ValueError("Set JARVIS_PIPER_MODEL and JARVIS_HINDI_MODEL to installed .onnx paths in .env.")
        print("Verified Piper", path.name)
    native_audio.requires()
    subprocess.run(["/usr/bin/python3", "-I", "-c",
                    'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk,Gio'], check=True)
    devices = native_audio.devices()
    for device in devices["inputs"]:
        print("Input", device["label"], "(default)" if device["name"] == devices["default"] else "")
    print("Output", devices["output"])
    if not devices["inputs"] or not devices["output"]:
        raise ValueError("Connect an input and output device, then retry.")
    if not native_audio.unlocked():
        raise ValueError("Unlock the desktop. JARVIS requires a working ScreenSaver GetActive API.")
    print("No microphone opened. Start ./start.sh, choose Voice, select input and review Enable hands-free mode.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Offline check only, never download files")
    args = parser.parse_args()
    try:
        setup(args.check)
    except Exception as exc:
        msg = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        sys.exit(f"Voice setup incomplete. {msg} Check requirements.txt, model paths and README troubleshooting.")


if __name__ == "__main__":
    main()
