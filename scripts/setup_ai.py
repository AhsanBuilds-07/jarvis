#!/usr/bin/env python3
"""Explicit network setup. Starting JARVIS never pulls a model."""
import asyncio
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.ai import ollama_client
from backend.ai.ai_config import DIRECT_4B, USE_DIRECT_4B, Preferences


async def setup():
    cli = ROOT / "scripts/ollama.sh"
    if not ollama_client.installed():
        sys.exit("Install Ollama from https://docs.ollama.com/linux first.")
    model = Preferences().model
    state = await ollama_client.status(model)
    daemon = None
    try:
        if not state["running"]:
            daemon = subprocess.Popen([cli, "serve"], stderr=subprocess.DEVNULL)
            for _ in range(40):
                await asyncio.sleep(.25)
                if (await ollama_client.status(model))["running"]:
                    break
            else:
                sys.exit("Ollama failed to start. Check ./scripts/ollama.sh serve.")
        subprocess.run([cli, "pull", model], check=True)
        state = await ollama_client.status(model)
        if not state["ready"]:
            sys.exit("The selected model did not pass local verification.")
        print(f"{model} ready.")
        if (model == "qwen3:4b" and state.get("required") and USE_DIRECT_4B
                and not Preferences().thinking and not state.get("direct_model")):
            print(f"This tag requires thinking. Fetching {DIRECT_4B} for direct replies.", flush=True)
            subprocess.run([cli, "pull", DIRECT_4B], check=True)
            if not (await ollama_client.status(model)).get("direct_model"):
                sys.exit("Direct model verification failed. Check ./scripts/ollama.sh list.")
    finally:
        if daemon and daemon.poll() is None:
            daemon.terminate()
            daemon.wait(timeout=10)


if __name__ == "__main__":
    asyncio.run(setup())
