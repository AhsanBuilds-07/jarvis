"""One inference at a time across tabs, with cancellation through task cancellation."""
import asyncio
from contextlib import aclosing
from time import perf_counter

from . import ollama_client
from .ai_config import THREADS, TIMEOUT, Preferences
from .conversation import Conversation
from .ollama_client import AIError
from .output import Answer
from .prompt_manager import system_prompt, language_cue


class AIService:
    def __init__(self):
        self.busy = asyncio.Lock()

    async def generate(self, history: Conversation, question: str, options: Preferences, *,
                       voice: bool, educational: bool, retry: bool, send, speak, voice_start=None):
        if self.busy.locked():
            raise AIError("Another chat is using the local model. Try again when it finishes.")
        start = perf_counter()
        await send("ai_processing")
        async with self.busy, asyncio.timeout(TIMEOUT):
            state = await ollama_client.status(options.model)
            await send("ai_ready" if state["ready"] else "ai_unavailable", data=state)
            if not state["ready"]:
                raise AIError(state["message"])
            direct = state.get("direct_model") if not options.thinking else None
            required = state.get("required") and not direct
            prompt = system_prompt(options, voice, educational)
            if required:
                prompt += " Keep internal deliberation under 50 tokens. Answer directly."
            limit = {"Brief": 256, "Auto": 1024, "Detailed": 2048}[options.length]
            # Some qwen3:4b releases are Thinking-only. Keep enough room
            # for the hidden tokens and never force them into message.content.
            if required or options.thinking:
                limit = max(limit, 1536)
            try:
                previous = [turn.question for turn in history.turns]
                user_text = question + language_cue(question, options.language, previous[:-1] if retry else previous)
                messages, output = history.prepare(prompt, user_text, options.context, limit, retry)
            except ValueError as exc:
                raise AIError(str(exc)) from None
            payload = dict(model=direct or options.model, messages=messages, stream=True, keep_alive="5m",
                           options=dict(num_ctx=options.context, num_predict=output, num_thread=THREADS,
                                        num_gpu=0, repeat_penalty=1.12, temperature=options.temperature))
            if required:
                payload["think"] = True
            elif direct or state["thinking"]:
                payload["think"] = options.thinking
            answer = Answer()
            full = ""
            timing = {"model": payload["model"]}
            async with aclosing(ollama_client.stream(payload)) as events:
                async for event in events:
                    # Ollama's separate message.thinking is intentionally never consumed.
                    content = event.get("message", {}).get("content", "")
                    done = event.get("done") is True
                    for piece in answer.feed(content, done):
                        if not full and not piece.strip():
                            continue
                        if not full:
                            now = perf_counter()
                            timing["first_ms"] = round((now - start) * 1000)
                            if voice_start is not None:
                                timing["voice_ms"] = round((now - voice_start) * 1000)
                            await send("ai_response_start")
                        full += piece
                        if len(full) > 32000:
                            raise AIError("Response too large. Ask for a shorter answer.")
                        await send("ai_response_chunk", text=piece)
                        speak(piece)
                    if done:
                        if not full:
                            raise AIError("No visible answer in this context. Try qwen3:1.7b with thinking disabled.")
                        count, duration = event.get("eval_count", 0), event.get("eval_duration", 0)
                        if type(count) is not int or type(duration) not in (float, int):
                            raise AIError("Invalid response statistics.")
                        if duration > 0 and count > 0:
                            timing["tokens_per_second"] = round(count * 1e9 / duration, 2)
                        timing["total_ms"] = round((perf_counter() - start) * 1000)
                        history.remember(question, full, count, retry)
                        await send("ai_response_complete", timing=timing, truncated=event.get("done_reason") == "length")
