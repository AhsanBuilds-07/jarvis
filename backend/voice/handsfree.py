"""A single opt-in native assistant owned by FastAPI, independent of dashboard tabs."""
import asyncio
from collections import deque
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import time
import uuid

from backend.ai.ai_config import Preferences, VoiceOptions
from backend.ai.conversation import Conversation
from backend.ai.ollama_client import AIError
from backend.automation.common import Unavailable, open_default
from backend.config.settings import ROOT, settings
from backend.session import Session, Request, Task, brain
from . import native_audio as audio
from .dialogue import Context, WAKE, STOP, SLEEP, OFF, suggest_app
from .playback import SpeechQueue
from .wake_word import Endpoint, Silero, WakeWord

CONSENT = ROOT / ".runtime" / "hands-free.json"
ACK = ("Yes, Ahsan?", "I'm listening.", "How can I help?", "हाँ अहसान, बोलिए।")
NEXT = {
    "DISABLED": {"STANDBY"},
    "STANDBY": {"WAKE_DETECTED", "SPEAKING"},
    "WAKE_DETECTED": {"LISTENING", "SPEAKING", "TRANSCRIBING"},
    "LISTENING": {"TRANSCRIBING", "SPEAKING"},
    "TRANSCRIBING": {"UNDERSTANDING", "SPEAKING"},
    "UNDERSTANDING": {"EXECUTING", "THINKING", "SPEAKING"},
    "EXECUTING": {"CONFIRMATION_REQUIRED", "SPEAKING"},
    "CONFIRMATION_REQUIRED": {"EXECUTING", "SPEAKING"},
    "THINKING": {"SPEAKING"},
    "SPEAKING": {"LISTENING", "THINKING"},
    "FOLLOW_UP": {"LISTENING", "TRANSCRIBING", "SPEAKING"},
    "ERROR": {"STANDBY"},
}


class NativeSession(Session):
    """Reuse the trusted request pipeline and generation lock, with a native output sink."""
    def __init__(self, owner):
        super().__init__(None, owner.voice)
        self.owner = owner
        self.context = Context()
        self.engine.guard = self.guard
        self.engine.record = self.record

    def record(self, action, result):
        self.context.record(action, result)

    async def guard(self, step):
        if (not self.owner.capturing or not self.owner.ready.is_set() or
                not await asyncio.to_thread(audio.unlocked)):
            raise Unavailable("Desktop locked or microphone unavailable. Nothing started.")
        self.owner.transition("EXECUTING")

    def spoken_response(self, answer):
        return self.owner.response

    async def send(self, kind, **data):
        o = self.owner
        if kind == "confirmation_required":
            o.transition("CONFIRMATION_REQUIRED", review=data)
        elif kind == "automation_processing":
            o.transition("EXECUTING")
        elif kind == "ai_processing":
            o.transition("THINKING")
        elif kind == "ai_response_chunk":
            o.response += data["text"]
            o.publish()
        elif kind == "ai_response_complete":
            self.context.topic = self.history.turns[-1].question
        elif kind == "mode_state":
            o.mode = data.get("mode")
            o.publish()
        elif kind == "profile":
            o.publish()
        elif kind == "audio_unavailable":
            o.error = "No matching Piper voice. Check ./setup_voice.sh."
            o.publish()
        elif kind == "response":
            if data.get("action") == "add_task":
                o.response = o.add_task(data["task"])
            else:
                o.response = data["text"]
            o.publish()
        elif kind in {"ai_error", "voice_error"}:
            o.response = data["message"]
            o.publish()

    async def command(self, text):
        o = self.owner
        try:
            text = self.context.resolve(text)
            cmd = text.casefold()
            if cmd in {"kaise ho", "aap kaise ho", "कैसे हो", "आप कैसे हो"}:
                return await o.say("मैं बढ़िया हूँ। आप कैसे हो?" if settings.hindi_model.is_file() else "I'm doing well. How are you?")
            if cmd in {"aaj kya karun", "आज क्या करूँ"}:
                text = "Show my pending tasks"
            if cmd == "cancel timer":
                return await o.say(o.cancel_timer())
            timer = re.fullmatch(r"(?:set |start )?(?:a )?timer (?:for )?(\d{1,3}) (minutes?|seconds?)", cmd)
            if timer:
                return await o.say(o.schedule(int(timer[1]), timer[2]))
            if re.search(r"\b(?:which app should i (?:open|use)|need (?:an? )?(?:app|program) (?:for|to)|open (?:an? |the )?(?:program|app) (?:to|for))\b", cmd):
                o.transition("THINKING")
                try:
                    async with asyncio.timeout(18):
                        app = await suggest_app(text, brain, self.options)
                except (AIError, ValueError, TimeoutError):
                    app = None
                return await o.say(f"Did you mean {app}? Please say Open {app}." if app else "Which application should I open?")
        except Unavailable as exc:
            return await o.say(str(exc))

        if not text or len(text) > 1000 or "\n" in text:
            return await o.say("Please repeat the command.")
        req = Request(type="command", command=text, tasks=list(o.tasks),
                      options=Preferences(length="Brief"))
        self.select(req.options)
        self.speech = SpeechQueue(self.voice, VoiceOptions(enabled=True), self.reply, native=o.play)
        self.speech.remaining = 380
        queue = self.speech
        try:
            await self.respond(req)
            if queue.worker:
                await queue.worker
            elif o.response and self.speech is None:
                await o.say(o.response, display=False)
        finally:
            await self.silence()


class HandsFree:
    def __init__(self, voice, consent=CONSENT):
        self.voice, self.consent = voice, consent
        self.cfg = voice.wake_word.timing
        self.session = NativeSession(self)
        self.state = "DISABLED"
        self.error = self.transcript = self.response = self.selected = self.source = ""
        self.enabled = self.capturing = self.playing = False
        self.level = self.output = self.noise = self.score = 0.
        self.clipping = False
        self.latency = self.mode = self.timer = self.deadline = None
        self.worker = self.capture = self.turn = self.indicator = None
        self.muted_until = self.last_meter = 0.
        self.listeners = set()
        self.tasks = []
        self.unsynced = set()
        self.ack_cache = {}
        self.ack_index = 0
        self.revision = 0
        self.lifecycle = asyncio.Lock()
        self.ready = asyncio.Event()
        self.device_event = asyncio.Event()
        self.alarm = False
        self.manual = set()

    def snapshot(self):
        return dict(enabled=self.enabled, state=self.state, capturing=self.capturing,
                    selected=self.selected, source=self.source, error=self.error,
                    level=round(self.level, 3), noise=round(self.noise, 3), clipped=self.clipping,
                    output=round(self.output, 3), score=round(self.score, 3), threshold=self.cfg.threshold,
                    transcript=self.transcript, response=self.response, ms=self.latency,
                    mode=self.mode, eco=self.session.eco, timer=self.deadline)

    def publish(self, *, meter=False):
        now = time.monotonic()
        if meter and (not self.listeners or now - self.last_meter < (.3 if self.state == "STANDBY" else .12)):
            return
        self.last_meter = now
        for event in self.listeners:
            event.set()

    def transition(self, state, error="", review=None):
        if (state != self.state and state not in NEXT[self.state] and
                state not in {"ERROR", "DISABLED", "STANDBY"} and
                not (state == "FOLLOW_UP" and self.state not in {"DISABLED", "ERROR", "STANDBY"})):
            raise RuntimeError(f"Unexpected voice state {self.state} to {state}")
        self.state, self.error = state, error
        self.revision += 1
        self.publish()
        if self.indicator and self.indicator.returncode is None:
            label = ("Mic on · " + state.replace("_", " ").title() if self.capturing else
                     "Mic off · " + (error[:38] or state.title()))
            message = {"label": label}
            if review:
                message.update(token=review["token"], actions=review["actions"])
            with suppress(BrokenPipeError, ConnectionResetError):
                self.indicator.stdin.write((json.dumps(message) + "\n").encode())

    async def startup(self):
        if os.getenv("JARVIS_TEST_NO_CAPTURE") == "1":
            return
        if self.consent.is_file() and not self.consent.is_symlink():
            try:
                data = json.loads(self.consent.read_text())
                if data["enabled"] is True and isinstance(data["device"], str):
                    await self.enable(data["device"], remember=False)
            except (ValueError, TypeError, KeyError, OSError, Unavailable):
                self.transition("ERROR", "Cannot restore hands-free. Run setup and enable again.")

    async def enable(self, device="", remember=True):
        async with self.lifecycle:
            if self.enabled:
                return
            if self.manual:
                raise Unavailable("Finish push-to-talk first.")
            if os.getenv("JARVIS_TEST_NO_CAPTURE") == "1":
                raise Unavailable("Capture is disabled for testing.")
            audio.requires()
            if remember:
                await asyncio.to_thread(audio.source_name, device)
                if not await asyncio.to_thread(audio.unlocked):
                    raise Unavailable("Unlock the desktop first. A supported screen lock API is required.")
                if self.manual:
                    raise Unavailable("Finish push-to-talk first.")
                self.consent.parent.mkdir(mode=0o700, exist_ok=True)
                temporary = self.consent.with_suffix("." + uuid.uuid4().hex)
                with temporary.open("x") as handle:
                    os.fchmod(handle.fileno(), 0o600)
                    json.dump({"enabled": True, "device": device}, handle)
                temporary.replace(self.consent)
            self.selected = device
            self.enabled = True
            self.error = ""
            self.publish()
            self.worker = asyncio.create_task(self.run())

    async def disable(self, forget=True):
        async with self.lifecycle:
            self.enabled = False
            self.ready.clear()
            if self.worker:
                self.worker.cancel()
                await asyncio.gather(self.worker, return_exceptions=True)
                self.worker = None
            await self.session.engine.finish_mode(notify=False)
            self.session.engine.reviewed.clear()
            self.mode = None
            self.tasks.clear()
            self.unsynced.clear()
            self.cancel_timer()
            self.ack_cache.clear()
            self.voice.wake_word = WakeWord(self.cfg)
            self.transcript = self.response = self.source = ""
            self.session.history = Conversation()
            self.session.context = Context()
            self.level = self.output = self.score = self.noise = 0.
            self.latency = None
            self.transition("DISABLED")
            if forget and os.getenv("JARVIS_TEST_NO_CAPTURE") != "1":
                self.consent.unlink(missing_ok=True)

    async def run(self):
        revoke = False
        try:
            await asyncio.to_thread(self.voice.wake_word.load)
            if not self.voice.available:
                raise Unavailable("Set up the English Piper voice before enabling the microphone.")
            vad = await asyncio.to_thread(Silero)
            self.indicator = await asyncio.create_subprocess_exec(
                "/usr/bin/python3", "-I", str(Path(__file__).with_name("indicator.py")),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL)
            self.capture = asyncio.create_task(self.listen(vad))
            while True:
                line = await asyncio.wait_for(self.indicator.stdout.readline(), 6)
                if not line:
                    break
                event = json.loads(line)
                action = event["event"]
                if action == "ready":
                    self.ready.set()
                elif action in {"locked", "unsupported"}:
                    self.ready.clear()
                    self.device_event.set()
                    self.transition("ERROR", "Desktop locked or lock API unavailable.")
                elif action == "stop":
                    await self.interrupt()
                elif action == "disable":
                    revoke = True
                    return
                elif action == "dashboard":
                    asyncio.create_task(asyncio.to_thread(open_default, "http://127.0.0.1:8765"))
                elif action == "decision" and self.ready.is_set() and self.capturing:
                    if self.session.engine.approval.decide(event["token"], event["approve"]):
                        self.transition("EXECUTING")
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        finally:
            self.ready.clear()
            if self.capture:
                self.capture.cancel()
                await asyncio.gather(self.capture, return_exceptions=True)
                self.capture = None
            await self.interrupt(False)
            if self.indicator and self.indicator.returncode is None:
                self.indicator.stdin.close()
                try:
                    await asyncio.wait_for(self.indicator.wait(), 1)
                except TimeoutError:
                    self.indicator.kill()
                    await self.indicator.wait()
            self.indicator = None
            if revoke:
                asyncio.create_task(self.disable())
            elif self.enabled:
                self.transition("ERROR", "Mic off. Check models and GTK with ./setup_voice.sh. Disable and retry.")

    async def interrupt(self, follow=True):
        if self.turn:
            self.session.engine.stop.set()
            self.turn.cancel()
            await asyncio.gather(self.turn, return_exceptions=True)
            self.turn = None
        if follow and self.capturing and self.ready.is_set() and self.state != "ERROR":
            self.transition("FOLLOW_UP" if self.state != "STANDBY" else "STANDBY")

    def sync_tasks(self, tasks):
        # Merge unseen browser tasks with unacknowledged native additions.
        known = {t.id for t in tasks}
        self.unsynced.difference_update(known)
        pending = [t for t in self.tasks if t.id in self.unsynced]
        self.tasks = (pending + list(tasks))[:300]
        self.publish()

    def add_task(self, name):
        if len(self.tasks) >= 300:
            return "The task list is full."
        task = Task(id="native-" + uuid.uuid4().hex, name=name)
        self.tasks.append(task)
        self.unsynced.add(task.id)
        self.publish()
        return "Task added for this session. " + name

    def cancel_timer(self):
        if self.timer:
            self.timer.cancel()
            self.timer = self.deadline = None
            self.alarm = False
            self.publish()
            return "Timer cancelled."
        return "No timer is running."

    def schedule(self, amount, unit):
        seconds = amount * (60 if unit.startswith("minute") else 1)
        if not 1 <= seconds <= 10800:
            return "Choose between one second and three hours."
        if self.timer:
            return "You already have a timer. Say cancel timer first."
        self.timer = asyncio.get_running_loop().call_later(seconds, self.ring)
        self.deadline = time.time() + seconds
        self.publish()
        return f"Timer set for {amount} {unit}."

    def ring(self):
        self.alarm = True
        self.deadline = None
        self.publish()

    async def play(self, data):
        if not self.capturing or not self.ready.is_set():
            return
        self.playing = True
        self.transition("SPEAKING")
        def update(value):
            self.output = value
            self.publish(meter=True)
        try:
            await asyncio.wait_for(audio.play(data, update), 45)
        finally:
            self.playing = False
            self.muted_until = time.monotonic() + .48
            self.output = 0.
            self.publish()

    async def say(self, text, ack=False, display=True):
        if display:
            self.response = text
            self.publish()
        data = self.ack_cache.get(text) if ack else None
        if not data:
            data = await self.voice.synthesize(text[:320], settings.speech_rate, settings.speech_volume)
            if not data:
                raise Unavailable("Voice unavailable. Check Piper with ./setup_voice.sh.")
            if ack:
                data = audio.chime(data)
                self.ack_cache[text] = data
        await self.play(data)

    async def answer(self, clip=None, alarm=False):
        try:
            async with asyncio.timeout(180):
                if alarm:
                    self.timer = None
                    self.alarm = False
                    await self.say("Your timer has finished.", ack=True)
                    self.transition("STANDBY")
                    return
                if clip is None:
                    count = len(ACK) if settings.hindi_model.is_file() else len(ACK) - 1
                    text = ACK[self.ack_index % count]
                    self.ack_index += 1
                    await self.say(text, ack=True)
                    self.transition("LISTENING")
                    return
                self.transition("TRANSCRIBING")
                start = time.monotonic()
                async with asyncio.timeout(45):
                    result = await self.voice.pcm(clip)
                self.latency = round((time.monotonic() - start) * 1000)
                self.transcript = text = result["text"].strip()
                self.response = ""
                self.transition("UNDERSTANDING")
                key = WAKE.sub("", text).casefold().strip(" ,.!?।")
                if key in OFF:
                    asyncio.create_task(self.disable())
                    return
                if key in SLEEP:
                    await self.say("Okay. I'll be on standby.")
                    self.standby()
                    return
                if result.get("uncertain") or not text:
                    await self.say("I didn't catch that. Could you repeat it?")
                elif normalize_stop(text):
                    self.response = "Stopped."
                else:
                    await self.session.command(text)
                self.transition("FOLLOW_UP", self.error)
        except Exception as exc:
            message = str(exc) if isinstance(exc, Unavailable) else "Voice turn failed. Check Whisper and Piper with ./setup_voice.sh."
            self.transition("ERROR", message)
            await asyncio.sleep(2)
            self.standby()

    def standby(self):
        self.session.history = Conversation()
        self.session.context = Context()
        self.voice.wake_word.reset()
        self.score = 0.
        self.transition("STANDBY")

    async def watch_device(self):
        # Wake only for topology changes. A new media stream is not a device change.
        async with audio.process("/usr/bin/pactl", "subscribe", reader=True) as child:
            while line := await child.stdout.readline():
                if b" on server " in line or b" on source " in line:
                    try:
                        if await asyncio.to_thread(audio.source_name, self.selected) == self.source:
                            continue
                    except (OSError, Unavailable):
                        pass
                    break
        self.device_event.set()

    async def listen(self, vad):
        while self.enabled:
            await self.ready.wait()
            self.device_event.clear()
            watchers = []
            try:
                self.source = await asyncio.to_thread(audio.source_name, self.selected)
                if not self.ready.is_set() or not await asyncio.to_thread(audio.unlocked):
                    raise Unavailable("Desktop locked. Microphone paused.")
                async with audio.microphone(self.source) as read:
                    first = await read()
                    if not self.ready.is_set():
                        continue
                    self.capturing = True
                    self.standby()
                    watchers = [asyncio.create_task(self.frames(read, vad, first)),
                                asyncio.create_task(self.watch_device()),
                                asyncio.create_task(self.device_event.wait())]
                    await asyncio.wait(watchers, return_when=asyncio.FIRST_COMPLETED)
            except Exception:
                pass
            finally:
                self.capturing = False
                self.level = self.output = 0.
                for task in watchers:
                    task.cancel()
                await asyncio.gather(*watchers, return_exceptions=True)
                await self.interrupt(False)
                vad.reset()
                self.voice.wake_word.reset()
            if self.enabled:
                if self.ready.is_set():
                    self.transition("ERROR", "Microphone interrupted. Checking the input again…")
                    await asyncio.sleep(2)
                else:
                    self.transition("ERROR", "Microphone paused until desktop unlock.")

    async def check_stop(self, clip, turn):
        # Isolated cancellation channel. Even perfect recognition cannot grant
        # authority for *any* operation during a spoken reply.
        try:
            result = await asyncio.wait_for(self.voice.pcm(clip, interrupt=True), 6)
            if self.turn is turn and not turn.done() and normalize_stop(result["text"]):
                await self.interrupt()
        except Exception:
            pass

    async def preview(self, clip, revision):
        # Ephemeral display only. A partial transcript has no route to the engine.
        try:
            result = await asyncio.wait_for(self.voice.pcm(clip), 12)
            if self.state == "LISTENING" and self.revision == revision and not result.get("uncertain"):
                self.transcript = result["text"][:500] + "…"
                self.publish()
        except Exception:
            pass

    async def frames(self, read, vad, first):
        """Drain the native stream continuously so stale TTS never becomes a command."""
        wake = self.voice.wake_word
        ring = deque(maxlen=18)
        rev = -1
        endpoint = probe = preview = None
        preview_after = 5
        clip = first
        try:
            while self.ready.is_set():
                pcm = clip if clip is not None else await read()
                clip = None
                if not self.ready.is_set():
                    return
                self.level, self.clipping = audio.level(pcm)
                self.publish(meter=True)
                if self.revision != rev:
                    rev = self.revision
                    preview_after = 5
                    if preview:
                        preview.cancel()
                        await asyncio.gather(preview, return_exceptions=True)
                        preview = None
                    vad.reset()
                    endpoint = None
                    ring.clear()
                busy = self.turn and not self.turn.done()
                if busy:
                    # Without isolated headphones, discard every sample while
                    # playing and during the room echo tail. Never queue it.
                    if (self.state not in {"THINKING", "SPEAKING"} or
                            (not settings.headset and (self.playing or time.monotonic() < self.muted_until))):
                        endpoint = None
                        continue
                    if not probe or probe.done():
                        endpoint = endpoint or Endpoint(self.cfg, 4)
                        data = endpoint.feed(pcm, vad.score(pcm))
                        if data is not None or len(endpoint.audio) > 3 * 32000:
                            endpoint = None
                            if data:
                                probe = asyncio.create_task(self.check_stop(data, self.turn))
                    continue
                if time.monotonic() < self.muted_until:
                    continue
                if self.alarm and self.state in {"STANDBY", "FOLLOW_UP"}:
                    self.turn = asyncio.create_task(self.answer(alarm=True))
                    continue
                if self.state == "STANDBY":
                    ring.append(pcm)
                    if self.level < .25:
                        self.noise = .96 * self.noise + .04 * self.level
                    fired = wake.detect(pcm)
                    self.score = wake.score
                    if fired:
                        self.transcript = self.response = ""
                        self.transition("WAKE_DETECTED")
                        # The trigger is often inside the final syllable. Test
                        # for continued speech before sending any acknowledgement.
                        for old in list(ring)[-6:]:
                            vad.score(old)
                        tail = []
                        for _ in range(7):
                            part = await read()
                            ring.append(part)
                            tail.append(vad.score(part))
                        if not self.ready.is_set():
                            return
                        if sum(p >= self.cfg.vad for p in tail[3:]) >= 2:
                            self.transition("LISTENING")
                            rev = self.revision
                            endpoint = Endpoint(self.cfg, self.cfg.initial)
                            endpoint.audio.extend(b"".join(ring))
                        else:
                            self.turn = asyncio.create_task(self.answer())
                        ring.clear()
                elif self.state in {"LISTENING", "FOLLOW_UP"}:
                    endpoint = endpoint or Endpoint(self.cfg, self.cfg.follow if self.state == "FOLLOW_UP" else self.cfg.initial)
                    result = endpoint.feed(pcm, vad.score(pcm))
                    if result is not None:
                        endpoint = None
                        if result:
                            self.turn = asyncio.create_task(self.answer(result))
                        else:
                            self.standby()
                    elif endpoint.audio and self.state == "FOLLOW_UP":
                        self.transcript = ""
                        self.transition("LISTENING")
                        rev = self.revision
                    elif (settings.preview and not self.session.eco and
                          len(endpoint.audio) >= preview_after * 32000 and
                          not self.voice.busy.locked() and (not preview or preview.done())):
                        preview_after += 9
                        preview = asyncio.create_task(self.preview(bytes(endpoint.audio), rev))
        finally:
            for pending in (probe, preview):
                if pending:
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)


def normalize_stop(text):
    return re.sub(r"^(?:(?:hey )?jarvis[ ,]+)", "", text.casefold().strip(" ,.!?।")) in STOP
