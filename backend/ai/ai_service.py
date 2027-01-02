"""One inference at a time across tabs, with cancellation through task cancellation."""
import asyncio
from contextlib import aclosing
from time import perf_counter

from . import ollama_client
from .ai_config import MAX_TOKENS, THREADS, TIMEOUT, Preferences
from .conversation import Conversation
from .ollama_client import AIError
from .output import Answer
from .prompt_manager import HINGLISH_START, HINGLISH_STYLE, language_cue, response_language, system_prompt


class AIService:
    def __init__(self):
        self.busy = asyncio.Lock()

    async def generate(self, history: Conversation, question: str, options: Preferences, *,
                       voice: bool, educational: bool, retry: bool, send, speak, voice_start=None, eco=False):
        if self.busy.locked():
            raise AIError("Another chat is using the local model. Try again when it finishes.")
        start = perf_counter()
        async with self.busy, asyncio.timeout(TIMEOUT):
            await send("ai_processing")
            state = await ollama_client.status(options.model)
            await send("ai_ready" if state["ready"] else "ai_unavailable", data=state)
            if not state["ready"]:
                raise AIError(state["message"])
            direct = state.get("direct_model") if not options.thinking else None
            required = state.get("required") and not direct
            language = response_language(question, options.language)
            prompt = system_prompt(options, voice, educational)
            examples = ()
            opening = ""
            if language == "Hinglish":
                prompt += " Reply in Roman Hinglish, only Latin letters. No other scripts."
                examples = HINGLISH_STYLE
                # Direct Qwen replies can continue a short assistant opening.
                if educational and options.model.startswith("qwen3:") and not (required or options.thinking):
                    opening = HINGLISH_START
            if required:
                prompt += " Keep internal deliberation under 50 tokens. Answer directly."
            limit = {"Brief": min(256, MAX_TOKENS), "Auto": MAX_TOKENS, "Detailed": 2048}[options.length]
            # Some qwen3:4b releases are Thinking-only. Keep enough room
            # for the hidden tokens and never force them into message.content.
            if required or (state["thinking"] and options.thinking):
                limit = max(limit, 1536)
            try:
                previous = [turn.question for turn in history.turns]
                user_text = question + language_cue(question, language, previous[:-1] if retry else previous)
                messages, output = history.prepare(prompt, user_text, options.context, limit, retry, examples, opening)
            except ValueError as exc:
                raise AIError(str(exc)) from None
            payload = dict(model=direct or options.model, messages=messages, stream=True, keep_alive=options.keep_alive,
                           options=dict(num_ctx=options.context, num_predict=output, num_thread=min(4, THREADS) if eco else THREADS,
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
                    if opening and content.strip():
                        if not content.lstrip().startswith("Bilkul"):
                            content = opening + content
                        opening = ""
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
                        return
