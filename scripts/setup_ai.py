#!/usr/bin/env python3
"""Explicit network setup. Starting JARVIS never pulls a model."""
import asyncio
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.ai import ollama_client
from backend.ai.ai_config import Preferences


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
        if state.get("required"):
            print("This release requires thinking. For direct replies select qwen3:1.7b or qwen3:4b-q4_K_M.")
    finally:
        if daemon and daemon.poll() is None:
            daemon.terminate()
            daemon.wait(timeout=10)


if __name__ == "__main__":
    asyncio.run(setup())
