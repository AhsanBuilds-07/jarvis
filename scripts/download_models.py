#!/usr/bin/env python3
"""Download optional local voice models into the ignored models/ directory."""

import argparse
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models"


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare JARVIS offline voice models")
    parser.add_argument("--whisper", default="base", help="Faster-Whisper size, e.g. base or small")
    parser.add_argument("--piper-voice", default="", help="Optional Piper voice, e.g. en_US-lessac-medium")
    args = parser.parse_args()
    MODEL_DIR.mkdir(exist_ok=True)

    from faster_whisper import WhisperModel

    print(f"Downloading/loading Faster-Whisper {args.whisper} (CPU INT8)…")
    WhisperModel(args.whisper, device="cpu", compute_type="int8", download_root=str(MODEL_DIR))
    print("Faster-Whisper is ready.")

    if args.piper_voice:
        print(f"Downloading Piper voice {args.piper_voice}…")
        subprocess.run(
            [sys.executable, "-m", "piper.download_voices", args.piper_voice, "--data-dir", str(MODEL_DIR / "piper")],
            check=True,
        )
        print("Piper voice downloaded. Set JARVIS_PIPER_MODEL to its .onnx file.")
    else:
        print("Piper skipped. Re-run with --piper-voice en_US-lessac-medium when desired.")


if __name__ == "__main__":
    main()
