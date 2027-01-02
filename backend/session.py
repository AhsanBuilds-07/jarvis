"""Per-WebSocket state. Receiving, metrics and generation progress independently."""
import asyncio
from time import perf_counter
import secrets

from backend.voice import native_audio
from typing import Literal

from fastapi import WebSocketDisconnect
from pydantic import Field, ValidationError

from backend.ai import ollama_client
from backend.ai.ai_config import Checked, Preferences, VoiceOptions, effective
from backend.ai.ai_service import AIService
from backend.ai.conversation import Conversation
from backend.ai.intent_router import route
from backend.ai.ollama_client import AIError
from backend.automation.common import Unavailable
from backend.automation.engine import Engine
from backend.automation.controls import capabilities, sliders
from backend.commands.command_handler import CommandHandler
from backend.config.settings import settings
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
                  "ai_cancel", "new_chat", "clear_chat", "regenerate", "ai_status",
                  "confirm_action", "visibility", "controls_status", "quality", "ai_unload", "native_control"]
    control: Literal["devices", "prepare", "enable", "disable", "stop", "tasks"] | None = None
    device: str = Field(default="", max_length=240)
    token: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,64}$")
    approve: bool | None = None
    hidden: bool = False
    eco: bool = False
    id: int = Field(default=0, ge=0, le=2**53)
    command: str = Field(default="", max_length=4096)
    tasks: list[Task] = Field(default_factory=list, max_length=300)
    options: Preferences = Field(default_factory=Preferences)
    voice_options: VoiceOptions = Field(default_factory=VoiceOptions)


class Session:
    def __init__(self, socket, voice, native=None):
        self.native = native
        self.challenge = None
        self.socket, self.voice = socket, voice
        self.write_lock = asyncio.Lock()
        self.history = Conversation()
        self.eco = settings.eco
        self.hidden = False
        self.preferred = Preferences()
        self.options = effective(self.preferred, self.eco)
        self.last_generated = None
        self.model = self.options.model
        self.last_id = 0
        self.expiry = None
        self.unloading = None
        self.engine = Engine(self.reply, self.unload, self.set_profile, guard=self.check_lock)
        self.redraw = asyncio.Event()
        self.controls = None
        self.active = None
        self.speech = None
        self.capture = None
        self.current_id = 0
        self.refresh = asyncio.Event()

    async def check_lock(self, step):
        if step.risk == "sensitive" and not await asyncio.to_thread(native_audio.unlocked):
            raise Unavailable("Unlock the desktop first. A supported screen lock API is required.")

    async def native_events(self):
        native = self.native
        changed = asyncio.Event()
        native.listeners.add(changed)
        changed.set()
        enabled = False
        previous = None
        try:
            while True:
                await changed.wait()
                changed.clear()
                if native.enabled and not enabled:
                    await self.silence()
                    previous = None
                enabled = native.enabled
                await self.send("native_state", data=native.snapshot())
                ids = [(task.id, task.done) for task in native.tasks]
                if ids != previous and enabled:
                    await self.send("native_tasks", data=[t.model_dump() for t in native.tasks])
                    previous = ids
        finally:
            native.listeners.discard(changed)

    async def control_native(self, req):
        native = self.native
        if not native:
            raise ValueError
        try:
            if req.control == "devices":
                await self.send("input_devices", data=await asyncio.to_thread(native_audio.devices))
            elif req.control == "prepare":
                token = secrets.token_urlsafe(24)
                self.challenge = token, perf_counter() + 35, req.device
                await self.send("native_consent", token=token, device=req.device)
            elif req.control == "enable":
                consent, self.challenge = self.challenge, None
                if (not consent or not secrets.compare_digest(consent[0], req.token)
                        or perf_counter() >= consent[1] or req.approve is not True):
                    raise Unavailable("Microphone permission expired or denied. Please review again.")
                await native.enable(consent[2])
            elif req.control == "disable":
                self.challenge = None
                await native.disable()
            elif req.control == "stop":
                await native.interrupt()
            elif req.control == "tasks" and native.enabled:
                native.sync_tasks(req.tasks)
            else:
                raise ValueError
        except (Unavailable, OSError, ValueError) as exc:
            await self.send("native_error", message=str(exc) if isinstance(exc, Unavailable) else "Check audio support and permissions.")

    async def send(self, kind, **fields):
        async with self.write_lock:
            await self.socket.send_json({"type": kind, **fields})

    async def reply(self, kind, **fields):
        if kind == "mode_state":
            self.redraw.set()
        if kind == "ai_response_complete":
            self.last_generated = fields["timing"]["model"]
        await self.send(kind, id=self.current_id, **fields)

    def select(self, options):
        self.preferred = options
        self.options = effective(options, self.eco)
        self.model = self.options.model

    async def set_profile(self, eco):
        self.eco = eco
        self.select(self.preferred)
        self.redraw.set()
        self.refresh.set()
        await self.send("profile", eco=eco)
        message = "Eco mode enabled." if eco else "Normal performance restored."
        if eco and self.last_generated:
            # Only consider a model actually used by this tab. Never warm one.
            if brain.busy.locked():
                return message + " Model busy. Its existing idle timeout still applies."
            async with brain.busy:
                try:
                    message += " " + await ollama_client.unload(self.last_generated)
                    self.last_generated = None
                except AIError as exc:
                    message += " " + str(exc)
        return message

    async def unload(self, options=None):
        if brain.busy.locked():
            raise Unavailable("Wait until the active generation finishes.")
        async with brain.busy:
            options = options or self.options
            state = await ollama_client.status(options.model)
            if not state["ready"]:
                raise AIError(state["message"])
            model = options.model if options.thinking else state.get("direct_model", options.model)
            message = await ollama_client.unload(model)
            if self.last_generated == model:
                self.last_generated = None
            self.refresh.set()
            return message

    async def request_unload(self, options):
        try:
            message = await self.unload(options)
        except (AIError, Unavailable) as exc:
            message = str(exc)
        await self.send("ai_unload_result", message=message)
        self.refresh.set()

    async def panel(self):
        await self.send("controls", data=await asyncio.to_thread(sliders))

    async def monitor(self):
        while True:
            self.redraw.clear()
            await self.send("metrics", data=await asyncio.to_thread(metrics))
            light = self.eco or self.engine.mode in {"study", "focus"}
            delay = 45 if self.hidden else 10 if light else 4
            try:
                async with asyncio.timeout(delay):
                    await self.redraw.wait()
            except TimeoutError:
                pass

    async def check_ai(self):
        while True:
            self.refresh.clear()
            if self.hidden:
                await self.refresh.wait()
                continue
            state = await ollama_client.status(self.model)
            if state["model"] == self.model:
                await self.send("ai_ready" if state["ready"] else "ai_unavailable", data=state,
                                defaults=Preferences().model_dump(), voice_defaults=VoiceOptions().model_dump())
            try:
                async with asyncio.timeout(120):
                    await self.refresh.wait()
            except TimeoutError:
                pass

    def spoken_response(self, answer):
        return answer.response

    async def silence(self):
        if self.speech:
            await self.speech.stop()
            self.speech = None

    async def cancel(self):
        self.capture = None
        if self.native:
            self.native.manual.discard(self)
        self.engine.stop.set()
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
            # A retry is strictly a model request. No assistant output is parsed.
            if not retry:
                answer = await self.engine.perform(text, req.tasks)
                if answer is not None:
                    await self.reply("response", text=answer, action=None)
                    if self.speech:
                        self.speech.feed(answer)
                    return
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
                options = effective(req.options, self.eco)
                try:
                    await brain.generate(self.history, text, options, voice=bool(audio) or self.socket is None, eco=self.eco,
                                         educational=intent.category == "education", retry=retry,
                                         send=self.reply, speak=self.speech.feed if self.speech else lambda _: None,
                                         voice_start=started)
                finally:
                    self.refresh.set()
                    if self.expiry:
                        self.expiry.cancel()
                    self.expiry = asyncio.get_running_loop().call_later(options.keep_alive + 1, self.refresh.set)
            else:
                tasks = [task.model_dump() for task in req.tasks]
                answer = await asyncio.to_thread(commands.execute, intent, tasks)
                await self.reply("response", text=answer.response, action=answer.action, task=answer.task)
                if self.speech:
                    self.speech.feed(self.spoken_response(answer))
        except (AIError, TimeoutError) as exc:
            await self.silence()
            await self.reply("ai_error", message=str(exc) if isinstance(exc, AIError) else "Generation timed out.")
        except (Unavailable, OSError) as exc:
            message = str(exc) if isinstance(exc, Unavailable) else "Check access to the approved folder or utility."
            await self.reply("action_result", label="Request", ok=False, detail=message)
            await self.reply("response", text=message, action=None)
            if self.speech:
                self.speech.feed(message)
        except WebSocketDisconnect:
            return
        except Exception:
            await self.silence()
            await self.reply("ai_error", message="Could not finish this request. Please try again.")
        finally:
            if self.speech:
                self.speech.finish()

    async def dispatch(self, req):
        kind = req.type
        if kind == "native_control":
            await self.control_native(req)
            return
        if kind == "confirm_action":
            if req.model_fields_set == {"type", "token", "approve"}:
                self.engine.approval.decide(req.token, req.approve)
            return
        if kind == "visibility":
            if self.hidden != req.hidden:
                self.hidden = req.hidden
                self.redraw.set()
                if not self.hidden:
                    self.refresh.set()
            return
        if kind == "quality":
            self.preferred = req.options
            message = await self.set_profile(req.eco)
            if req.eco:
                await self.send("ai_unload_result", message=message)
            return
        if kind == "controls_status":
            if not self.controls or self.controls.done():
                self.controls = asyncio.create_task(self.panel())
            return
        if kind == "wake_word_status":
            await self.send("voice_status", data=self.voice.status())
            return
        if kind in {"ai_status", "ai_unload"}:
            self.select(req.options)
            if kind == "ai_status":
                self.refresh.set()
            elif not self.unloading or self.unloading.done():
                self.unloading = asyncio.create_task(self.request_unload(self.options))
            return
        control = route(req.command).command if kind == "command" else ""
        if kind == "command":
            text = req.command.lower().strip(" .!?")
            if text in {"cancel", "cancel operation", "cancel power action", "cancel pending power action"}:
                control = "cancel"
            if text in {"cancel shutdown", "cancel restart", "cancel suspend"} and self.engine.approval.pending:
                control = "cancel"
        if kind == "speaking_stopped" or control == "stop_speaking":
            await self.silence()
            await self.reply("speaking_stopped")
            if kind == "command":
                await self.send("response", id=req.id, text="Stopped.", action="stop_speaking")
            return
        if kind == "ai_cancel" and req.id and self.current_id != req.id and (self.capture or (self.active and not self.active.done())):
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
        if kind != "audio_end" and req.id:
            if req.id <= self.last_id:
                await self.send("request_error", id=req.id, message="Duplicate or stale request.")
                return
            self.last_id = req.id
        audio = None
        if kind == "audio_end":
            if not self.capture:
                raise ValueError
            req, audio = self.capture
            if self.native:
                self.native.manual.discard(self)
            self.capture = None
            await self.reply("listening_stopped")
        else:
            await self.silence()
            self.current_id = req.id
            self.select(req.options)
            if self.native and self.native.enabled:
                if kind == "audio_start":
                    raise ValueError
            else:
                self.speech = SpeechQueue(self.voice, req.voice_options, self.reply)
            if kind == "audio_start":
                if self.native:
                    if self.native.manual:
                        raise ValueError
                    self.native.manual.add(self)
                self.capture = (req, AudioManager())
                await self.reply("listening_started")
                return
            if kind == "command":
                if not req.command.strip():
                    raise ValueError
                await self.reply("command_ack", command=req.command)
        self.active = asyncio.create_task(self.respond(req, audio))

    async def run(self):
        await self.send("connected", message="Live link online", capabilities=await asyncio.to_thread(capabilities), eco=self.eco)
        await self.send("voice_status", data=self.voice.status())
        workers = [asyncio.create_task(self.monitor()), asyncio.create_task(self.check_ai())]
        if self.native:
            workers.append(asyncio.create_task(self.native_events()))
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
                    if self.native:
                        self.native.manual.discard(self)
                    self.capture = None
                    await self.send("request_error", message="Invalid request. Check settings, text length or audio size.")
        finally:
            if self.controls:
                workers.append(self.controls)
            if self.unloading:
                workers.append(self.unloading)
            for worker in workers:
                worker.cancel()
            await self.cancel()
            if self.expiry:
                self.expiry.cancel()
            await self.engine.finish_mode(notify=False)
            await asyncio.gather(*workers, return_exceptions=True)
