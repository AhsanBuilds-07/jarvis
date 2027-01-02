"""Ollama's loopback-only streaming interface. No tools, redirects or proxies."""
import json
import shutil
from contextlib import asynccontextmanager

import httpx

from backend.config.settings import ROOT
from .ai_config import DIRECT_4B, OLLAMA, USE_DIRECT_4B, local_name


class AIError(Exception):
    """Safe to show. Never attach prompts, API bodies or raw exceptions."""


def installed():
    return bool(shutil.which("ollama") or (ROOT / ".runtime/ollama/bin/ollama").is_file())


_http: httpx.AsyncClient | None = None


@asynccontextmanager
async def client():
    # Standalone setup and launcher checks each run in a short-lived event loop.
    if _http is not None:
        yield _http
        return
    limits = httpx.Limits(max_connections=6, max_keepalive_connections=2, keepalive_expiry=30)
    async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False, timeout=2.0, limits=limits) as http:
        yield http


@asynccontextmanager
async def pool():
    """Share one connection pool for the FastAPI lifespan."""
    global _http
    async with client() as http:
        _http = http
        try:
            yield
        finally:
            _http = None


async def resident_models(http):
    response = await http.get("/api/ps")
    response.raise_for_status()
    return {item["name"] for item in response.json()["models"] if local_name(item.get("name"))}


async def status(model: str) -> dict:
    result = dict(installed=installed(), running=False, models=[], model=model, thinking=False, ready=False)
    try:
        async with client() as http:
            response = await http.get("/api/tags")
            response.raise_for_status()
            models = [item["name"] for item in response.json()["models"]
                      if local_name(item.get("name")) and not item.get("remote_model") and not item.get("remote_host")]
            result.update(running=True, models=sorted(models))
            if model not in models:
                return dict(result, message=f"Model missing. Run ./scripts/ollama.sh pull {model}")
            details = await http.post("/api/show", json={"model": model})
            details.raise_for_status()
            info = details.json()
            if info.get("remote_model") or info.get("remote_host"):
                result["models"].remove(model)
                return dict(result, message="Select a local model. Remote inference is disabled.")
            values = info.get("thinking", {}).get("values")
            boolean_thinking = (True in values and False in values if values is not None else
                                "thinking" in info.get("capabilities", []) and not model.startswith("gpt-oss"))
            result.update(ready=True, thinking=boolean_thinking, required=values == [True],
                          message="Local AI online")
            # The current 4b alias sometimes resolves to Thinking-2507. Its
            # separate hybrid quantization supports an actual direct reply.
            if USE_DIRECT_4B and model == "qwen3:4b" and result["required"] and DIRECT_4B in models:
                direct = await status(DIRECT_4B)
                if direct["ready"] and direct["thinking"]:
                    result["direct_model"] = DIRECT_4B
            # Older daemons may lack /ps. Chat can still work without the indicator.
            try:
                result["loaded"] = sorted(await resident_models(http) & set(models))
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                result["loaded"] = None
            return result
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        if result["running"]:
            return dict(result, message="Could not verify this local model. Check ollama list.")
        help_text = "Start Ollama with ./scripts/ollama.sh serve." if installed() else "Install Ollama from ollama.com, then run ollama serve."
        return dict(result, message=help_text)


async def stream(payload: dict):
    try:
        async with client() as http:
            async with http.stream("POST", "/api/chat", json=payload, timeout=httpx.Timeout(75, connect=3)) as response:
                if response.status_code == 404:
                    raise AIError("Model unavailable. Check ollama list and pull the selected model.")
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    event = json.loads(line)
                    if not isinstance(event, dict) or "error" in event:
                        raise AIError("Ollama could not finish. Check free RAM or choose a smaller model.")
                    if not isinstance(event.get("message", {}).get("content", ""), str):
                        raise AIError("Invalid local response.")
                    yield event
                    if event.get("done") is True:
                        return
                raise AIError("The model stopped before completing the response.")
    except httpx.TimeoutException:
        raise AIError("Ollama timed out. Try a shorter prompt or qwen3:1.7b.") from None
    except (ValueError, AttributeError, TypeError, httpx.HTTPError):
        raise AIError("Could not read the local response. Check Ollama and the selected model.") from None


async def unload(model):
    """Unload only a model already resident. Never warm an unloaded model."""
    try:
        async with client() as http:
            if not local_name(model) or model not in await resident_models(http):
                return "No selected model is resident."
            result = await http.post("/api/generate", json={"model": model, "keep_alive": 0, "stream": False}, timeout=12)
            result.raise_for_status()
            if model in await resident_models(http):
                return "Unload requested. Ollama still reports the model resident."
            return f"Unloaded {model}."
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        raise AIError("Could not verify model unloading.") from None
