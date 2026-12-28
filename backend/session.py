"""Per-WebSocket state. Receiving, metrics and generation progress independently."""
import asyncio
from time import perf_counter
from typing import Literal

from fastapi import WebSocketDisconnect
from pydantic import Field, ValidationError

from backend.ai import ollama_client
from backend.ai.ai_config import Checked, Preferences, VoiceOptions
from backend.ai.ai_service import AIService
from backend.ai.conversation import Conversation
from backend.ai.intent_router import route
from backend.ai.ollama_client import AIError
from backend.commands.command_handler import CommandHandler
from backend.system_metrics import metrics
from backend.voice.audio_manager import AudioManager
from backend.voice.playback import SpeechQueue

brain = AIService()
commands = CommandHandler()


class Task(Checked):
    name: str = Field(min_length=1, max_length=180)
    done: bool = False
    id: int | str | None = None


class Request(Checked):
    type: Literal["command", "audio_start", "audio_end", "speaking_stopped", "wake_word_status",
                  "ai_cancel", "new_chat", "clear_chat", "regenerate", "ai_status"]
    id: int = Field(default=0, ge=0, le=2**53)
    command: str = Field(default="", max_length=4096)
    tasks: list[Task] = Field(default_factory=list, max_length=300)
    options: Preferences = Field(default_factory=Preferences)
    voice_options: VoiceOptions = Field(default_factory=VoiceOptions)


class Session:
    def __init__(self, socket, voice):
        self.socket, self.voice = socket, voice
        self.write_lock = asyncio.Lock()
        self.history = Conversation()
        self.model = Preferences().model
        self.active = None
        self.speech = None
        self.capture = None
        self.current_id = 0
        self.refresh = asyncio.Event()

    async def send(self, kind, **fields):
        async with self.write_lock:
            await self.socket.send_json({"type": kind, **fields})

    async def reply(self, kind, **fields):
        await self.send(kind, id=self.current_id, **fields)

    async def monitor(self):
        while True:
            await self.send("metrics", data=await asyncio.to_thread(metrics))
            await asyncio.sleep(4)

    async def check_ai(self):
        while True:
            self.refresh.clear()
            state = await ollama_client.status(self.model)
            if state["model"] == self.model:
                await self.send("ai_ready" if state["ready"] else "ai_unavailable", data=state,
                                defaults=Preferences().model_dump(), voice_defaults=VoiceOptions().model_dump())
            try:
                await asyncio.wait_for(self.refresh.wait(), 30)
            except TimeoutError:
                pass

    async def silence(self):
        if self.speech:
            await self.speech.stop()
            self.speech = None

    async def cancel(self):
        self.capture = None
        if self.active:
            self.active.cancel()
            await asyncio.gather(self.active, return_exceptions=True)
            self.active = None
        await self.silence()

    async def respond(self, req, audio=None):
        retry = req.type == "regenerate"
        started = perf_counter() if audio else None
        try:
            text = req.command.strip()
            if audio:
                await self.reply("processing")
                try:
                    result = await self.voice.transcribe(audio)
                    text = (result.get("text") or "").strip()
                except Exception:
                    await self.reply("voice_error", message="Transcription failed. Check the audio and run scripts/download_models.py.")
                    return
                if not text or len(text) > 4096:
                    await self.reply("voice_error", message="I couldn't hear a short command. Try again.")
                    return
                await self.reply("transcription", text=text, language=result.get("language"))
            if retry:
                if not self.history.turns:
                    raise AIError("No completed AI response to regenerate in this chat.")
                text = self.history.turns[-1].question
            intent = route(text)
            if intent.command in {"stop_speaking", "cancel"}:
                await self.silence()
                await self.reply("speaking_stopped")
                await self.reply("response", text="Stopped.", action=intent.command)
                return
            if intent.command == "clear":
                self.history = Conversation()
                await self.reply("chat_cleared")
                return
            if intent.category in {"education", "conversation"}:
                await brain.generate(self.history, text, req.options, voice=bool(audio),
                                     educational=intent.category == "education", retry=retry,
                                     send=self.reply, speak=self.speech.feed if self.speech else lambda _: None,
                                     voice_start=started)
            else:
                tasks = [task.model_dump() for task in req.tasks]
                answer = await asyncio.to_thread(commands.execute, intent, tasks)
                await self.reply("response", text=answer.response, action=answer.action, task=answer.task)
                if self.speech:
                    self.speech.feed(answer.response)
        except (AIError, TimeoutError) as exc:
            await self.silence()
            await self.reply("ai_error", message=str(exc) if isinstance(exc, AIError) else "Generation timed out.")
        except (WebSocketDisconnect, OSError):
            return
        except Exception:
            await self.silence()
            await self.reply("ai_error", message="Could not finish this request. Please try again.")
        finally:
            if self.speech:
                self.speech.finish()

    async def dispatch(self, req):
        kind = req.type
        if kind == "wake_word_status":
            await self.send("voice_status", data=self.voice.status())
            return
        if kind == "ai_status":
            self.model = req.options.model
            self.refresh.set()
            return
        control = route(req.command).command if kind == "command" else ""
        if kind == "speaking_stopped" or control == "stop_speaking":
            await self.silence()
            await self.reply("speaking_stopped")
            if kind == "command":
                await self.send("response", id=req.id, text="Stopped.", action="stop_speaking")
            return
        if kind in {"ai_cancel", "new_chat", "clear_chat"} or control in {"cancel", "clear"}:
            await self.cancel()
            if kind == "ai_cancel" or control == "cancel":
                await self.send("ai_cancelled", id=req.id or self.current_id)
            else:
                self.history = Conversation()
                await self.send("chat_cleared", new=kind == "new_chat")
            return
        if (self.active and not self.active.done()) or (self.capture and kind != "audio_end"):
            await self.send("request_error", id=req.id, message="A request is already active.")
            return
        audio = None
        if kind == "audio_end":
            if not self.capture:
                raise ValueError
            req, audio = self.capture
            self.capture = None
            await self.reply("listening_stopped")
        else:
            await self.silence()
            self.current_id = req.id
            self.model = req.options.model
            self.speech = SpeechQueue(self.voice.tts, req.voice_options, self.reply)
            if kind == "audio_start":
                self.capture = (req, AudioManager())
                await self.reply("listening_started")
                return
            if kind == "command":
                if not req.command.strip():
                    raise ValueError
                await self.reply("command_ack", command=req.command)
        self.active = asyncio.create_task(self.respond(req, audio))

    async def run(self):
        await self.send("connected", message="Live link online")
        await self.send("voice_status", data=self.voice.status())
        workers = [asyncio.create_task(self.monitor()), asyncio.create_task(self.check_ai())]
        try:
            while True:
                event = await self.socket.receive()
                if event["type"] == "websocket.disconnect":
                    break
                try:
                    if event.get("bytes") is not None:
                        if not self.capture:
                            raise ValueError
                        self.capture[1].append(event["bytes"])
                        continue
                    raw = event.get("text", "")
                    if len(raw) > 100_000:
                        raise ValueError
                    req = Request.model_validate_json(raw)
                    await self.dispatch(req)
                except (ValidationError, ValueError):
                    self.capture = None
                    await self.send("request_error", message="Invalid request. Check settings, text length or audio size.")
        finally:
            for worker in workers:
                worker.cancel()
            await self.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
