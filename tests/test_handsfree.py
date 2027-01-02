"""No physical audio or laptop actions. Exercise native and web trust boundaries."""
import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

import app
from backend.automation import applications, registry
from backend.automation.command_router import parse
from backend.automation.common import Action, Unavailable
from backend.voice import native_audio
from backend.voice.dialogue import Context, normalize, suggest_app
from backend.voice.handsfree import HandsFree, normalize_stop
from backend.voice.voice_service import VoiceService
from backend.voice.wake_word import Endpoint, Timing, WakeWord
from socket_fixture import socket

BLOCK = bytes(2560)


class LocalVoice(unittest.TestCase):
    def test_missing_weights(self):
        with tempfile.TemporaryDirectory() as path, patch("backend.voice.wake_word.WAKE_DIR", Path(path)):
            wake = WakeWord()
            with self.assertRaisesRegex(RuntimeError, "Missing"):
                wake.load()
            self.assertFalse(wake.available)

    def test_login_option_is_explicit_and_non_destructive(self):
        from scripts.voice_autostart import configure
        with tempfile.TemporaryDirectory() as folder:
            entry, launcher = Path(folder)/"jarvis.desktop", Path(folder)/"My Jarvis"/"start.sh"
            configure(entry, launcher, False)
            self.assertIn("--eco", entry.read_text())
            configure(entry, launcher, True)
            self.assertFalse(entry.exists())
            entry.write_text("other program")
            with self.assertRaises(ValueError):
                configure(entry,launcher,True)
            self.assertEqual(entry.read_text(), "other program")

    def test_threshold_duplicate_and_cooldown(self):
        wake = WakeWord()
        self.assertFalse(wake.accept(.1, 10))
        self.assertTrue(wake.accept(.9, 10))
        self.assertFalse(wake.accept(.9, 10.08))
        self.assertFalse(wake.accept(.99, 11.99))
        self.assertTrue(wake.accept(.7, 12.1))
        with self.assertRaises(ValueError):
            Timing(threshold=0)

    def test_silence_click_and_endpoint(self):
        endpoint = Endpoint(Timing(), 8)
        for i in range(99):
            self.assertIsNone(endpoint.feed(BLOCK, float(i == 45)))
        self.assertEqual(endpoint.feed(BLOCK, 0), b"")
        endpoint = Endpoint(Timing(), 12)
        for i in range(149):
            self.assertIsNone(endpoint.feed(BLOCK, 0))
        self.assertEqual(endpoint.feed(BLOCK, 0), b"")
        endpoint = Endpoint(Timing(), 8)
        for p in [0]*12 + [1]*3 + [0]*8 + [1]*6 + [0]*9:
            self.assertIsNone(endpoint.feed(BLOCK, p))
        data = endpoint.feed(BLOCK, 0)
        self.assertTrue(data.startswith(BLOCK))
        self.assertEqual(len(data), (7+1+8+6+10)*len(BLOCK))

    def test_long_command_bound(self):
        endpoint = Endpoint(Timing(), 8)
        for _ in range(374):
            self.assertIsNone(endpoint.feed(BLOCK, 1))
        self.assertEqual(len(endpoint.feed(BLOCK, 1)), 30 * 32000)

    def test_names_language_and_parameters(self):
        for text in ("वी एस कोड खोलो", "VS Code kholo", "Open Visual Studio Code", "Jarvis VS Code kholo"):
            self.assertEqual(parse(normalize(text)), (Action("open_app", "VS Code"),))
        for text in ("Hey Jarvis, open Chrome", "Chrome kholo", "Mujhe Chrome chahiye",
                     "Can you please launch Google Chrome?"):
            self.assertEqual(parse(normalize(text)), (Action("open_app", "Chrome"),))
        with patch("backend.automation.controls.capabilities", return_value={"default_browser":"google-chrome"}):
            self.assertEqual(parse(normalize("Yaar browser chalu kar do"))[0].value, "Chrome")
        for text in ("Set volume to forty percent", "वॉल्यूम ४० प्रतिशत कर दो", "Volume 40 percent karo"):
            self.assertEqual(parse(normalize(text)), (Action("volume", "40"),))
        self.assertEqual(parse(normalize("Brightness thodi kam karo")), (Action("brightness", "down"),))
        self.assertEqual(parse(normalize("Volume 30 percent karo aur Spotify kholo")),
                         (Action("volume", "30"), Action("open_app","Spotify")))
        self.assertEqual(parse(normalize("Which application uses the most memory?"))[0].value, "top_ram")
        self.assertEqual(parse(normalize("YouTube bhi kholo"))[0].value, "youtube")
        self.assertEqual(normalize("Create a file named VS Code.txt"), "Create a file named VS Code.txt")

    def test_followup_no_blind_guess(self):
        c = Context()
        for text in ("Usko band karo", "Usme search karo", "Aur thoda badhao", "Isko explain karo",
                     "Open that again", "Wapas pehle wala karo", "Chrome or Chromium"):
            with self.assertRaises(Unavailable):
                c.resolve(text)
        c.record(Action("open_app","Chrome"), "Launch requested")
        self.assertEqual(c.resolve("Usko band karo"), "Close Chrome")
        c.record(Action("bookmark","youtube"), "Sent")
        self.assertEqual(c.resolve("Usme Python tutorial search karo"), "Search Python tutorial on youtube")
        self.assertEqual(c.resolve("Open that again"), "Open youtube")
        with self.assertRaises(Unavailable):
            c.resolve("Usme search karo")
        self.assertEqual(c.resolve("React hooks"), "Search React hooks on youtube")
        for n in (40,45):
            c.record(Action("volume",str(n)), f"Volume is {n}%.")
        self.assertEqual(c.resolve("Aur thoda badhao"), "Increase volume")
        self.assertEqual(c.resolve("Wapas pehle wala karo"), "Set volume to 40")

    def test_stop_only(self):
        for command in ("Stop", "Stop speaking", "Jarvis stop", "Bas", "Ruk jao", "Chup ho jao", "Wait"):
            self.assertTrue(normalize_stop(command))
        for command in ("Stop and restart", "Stop music", "Yes", "Open Chrome"):
            self.assertFalse(normalize_stop(command))

    def test_monitor_and_unknown_devices_blocked(self):
        info = dict(inputs=[dict(name="mic")], default="mic", output="sink")
        with patch.object(native_audio, "devices", return_value=info):
            self.assertEqual(native_audio.source_name(""), "mic")
            for selected in ("other", "sink.monitor", "--device=mic"):
                with self.assertRaises(Unavailable):
                    native_audio.source_name(selected)


class Background(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.v = VoiceService()
        self.r = HandsFree(self.v, Path(self.folder.name)/"permission.json")
        self.r.voice.pcm = AsyncMock()
        self.r.voice.wake_word.reset = Mock()
        self.r.voice.synthesize = AsyncMock(return_value=b"wav")
        self.r.play = AsyncMock()
        self.r.enabled = self.r.capturing = True
        self.r.ready.set()
        self.r.standby()
        self.r.transition("WAKE_DETECTED")
        self.r.transition("LISTENING")
        self.addAsyncCleanup(self.r.disable)

    async def say(self, text, uncertain=False):
        self.v.pcm.return_value = dict(text=text, uncertain=uncertain)
        await self.r.answer(BLOCK)

    async def test_command_works_without_browser_or_model(self):
        launch = Mock(return_value="Launch requested for Chrome.")
        with (patch.object(native_audio,"unlocked",return_value=True),
              patch.dict(applications.BINARIES, Chrome="mock"),
              patch.dict(registry.RULES, open_app=registry.Rule("low", launch, applications.APPS)),
              patch("backend.session.brain.generate") as model):
            await self.say("Hey Jarvis, open Chrome")
            self.assertEqual(self.r.state, "FOLLOW_UP")
            launch.assert_called_once()
            await self.say("Open that again")
            self.assertEqual(launch.call_count, 2)
            await self.say("Open Chrome", uncertain=True)
            self.assertEqual(launch.call_count, 2)
            self.assertIn("repeat", self.r.response)
            await self.say("Thank you Jarvis")
            self.assertEqual(self.r.state, "STANDBY")
            self.assertTrue(self.r.enabled)
            self.assertIsNone(self.r.session.context.app)
            model.assert_not_called()

    async def test_timer_and_tasks(self):
        await self.say("Set a timer for twenty five minutes")
        self.assertIsNotNone(self.r.deadline)
        await self.say("cancel timer")
        self.assertIsNone(self.r.timer)
        await self.say("Add a task to complete my assignment")
        await self.say("What are my pending tasks?")
        self.assertIn("complete my assignment", self.r.response)

    async def test_sensitive_approval_requires_desktop(self):
        run = Mock(return_value="Simulated")
        with (patch.dict(registry.RULES, power=registry.Rule("sensitive", run, registry.POWER)),
              patch.object(native_audio,"unlocked",return_value=False)):
            task = asyncio.create_task(self.say("Restart my laptop"))
            await asyncio.sleep(.01)
            self.assertEqual(self.r.state, "CONFIRMATION_REQUIRED")
            pending = self.r.session.engine.approval
            self.assertFalse(pending.decide("yes", True))
            self.assertTrue(pending.decide(pending.pending[0], True))
            await task
            self.assertIn("locked", self.r.response)
            run.assert_not_called()

    async def test_unauthorized_enable_and_tab_lifetime(self):
        other = HandsFree(VoiceService(), Path(self.folder.name)/"consent")
        with patch("app.handsfree", other), patch.object(other,"enable",new_callable=AsyncMock) as begin:
            async with socket() as first:
                first.send(type="native_control", control="prepare", device="mic")
                token = (await first.until("native_consent"))["token"]
                async with socket() as second:
                    second.send(type="native_control", control="enable", token=token, approve=True)
                    await second.until("native_error")
                    begin.assert_not_called()
                first.send(type="native_control", control="enable", token=token, approve=True)
                first.send(type="native_control", control="enable", token=token, approve=True)
                await first.until("native_error")
                begin.assert_awaited_once_with("mic")
            self.assertFalse(other.listeners)

    async def test_enable_once_and_restart_opt_in(self):
        await self.r.disable()
        async def wait():
            await asyncio.Future()
        with (patch.dict(os.environ, JARVIS_TEST_NO_CAPTURE="0"), patch.object(native_audio,"requires"),
              patch.object(native_audio,"unlocked",return_value=True), patch.object(native_audio,"source_name"),
              patch.object(self.r,"run",side_effect=wait) as start, patch("app.handsfree", self.r)):
            await self.r.startup()
            start.assert_not_called()
            await asyncio.gather(self.r.enable(), self.r.enable())
            async with socket() as tab1, socket() as tab2:
                self.assertTrue((await tab1.until("native_state"))["data"]["enabled"])
                self.assertTrue((await tab2.until("native_state"))["data"]["enabled"])
            self.assertTrue(self.r.enabled)
            start.assert_awaited_once()
            await self.r.disable(forget=False)
            await self.r.startup()
            await asyncio.sleep(.01)
            self.assertEqual(start.await_count, 2)
            await self.r.disable()
            self.assertFalse(self.r.consent.exists())

    async def test_echo_and_interrupt_only_channel(self):
        self.r.turn = asyncio.create_task(asyncio.sleep(30))
        self.v.pcm.return_value = {"text":"Shutdown my laptop"}
        with patch.object(self.r.session,"command") as command:
            await self.r.check_stop(BLOCK, self.r.turn)
            self.assertFalse(self.r.turn.done())
            self.v.pcm.return_value = {"text":"Jarvis stop"}
            await self.r.check_stop(BLOCK, self.r.turn)
            self.assertIsNone(self.r.turn)
            self.assertEqual(self.r.state,"FOLLOW_UP")
            command.assert_not_called()

    async def test_previews_cannot_act_or_overwrite_final_text(self):
        self.v.pcm.return_value = {"text":"Restart my laptop"}
        with patch.object(self.r.session,"command") as command:
            await self.r.preview(BLOCK,self.r.revision)
            self.assertIn("Restart", self.r.transcript)
            revision = self.r.revision
            self.r.transition("TRANSCRIBING")
            self.r.transcript = "Final text"
            await self.r.preview(BLOCK, revision)
            self.assertEqual(self.r.transcript, "Final text")
            command.assert_not_called()

    async def test_speaker_echo_dropped(self):
        self.r.transition("SPEAKING")
        self.r.playing = True
        self.r.turn = asyncio.create_task(asyncio.sleep(20))
        vad = Mock()
        read = AsyncMock(side_effect=[BLOCK]*20 + [EOFError()])
        with patch("backend.voice.handsfree.settings", headset=False):
            with self.assertRaises(EOFError):
                await self.r.frames(read,vad,BLOCK)
        vad.score.assert_not_called()
        self.v.pcm.assert_not_awaited()
        await self.r.interrupt()

    async def test_disconnect_and_reconnect(self):
        count = 0
        restored = asyncio.Event()
        @asynccontextmanager
        async def mic(source):
            nonlocal count
            count += 1
            if count == 1:
                raise OSError
            restored.set()
            yield AsyncMock(return_value=BLOCK)
        with (patch.object(native_audio, "source_name",return_value="mic"),
              patch.object(native_audio,"unlocked",return_value=True), patch.object(native_audio,"microphone",mic),
              patch.object(self.r, "frames",side_effect=lambda *args: None),
              patch.object(self.r, "watch_device",new_callable=AsyncMock)):
            task = asyncio.create_task(self.r.listen(Mock()))
            try:
                await asyncio.wait_for(restored.wait(),3)
                self.assertEqual(count,2)
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)

    async def test_model_unavailable_and_invalid_transition(self):
        with self.assertRaises(RuntimeError):
            self.r.transition("EXECUTING")
        with patch("backend.ai.ollama_client.status", return_value={"ready":False, "message":"Ollama unavailable."}):
            await self.say("Explain decorators.")
            self.assertIn("unavailable", self.r.response)
        self.v.pcm.side_effect = RuntimeError
        task = asyncio.create_task(self.r.answer(BLOCK))
        await asyncio.sleep(.02)
        self.assertEqual(self.r.state,"ERROR")
        await task
        self.assertEqual(self.r.state,"STANDBY")

    async def test_model_suggestion_is_only_a_question(self):
        async def stream(_):
            yield {"message":{"content":'{"intent":"open_application","application":"Chrome","shell":"bad"}'}}
        with patch("backend.ai.ollama_client.stream",stream), patch("backend.ai.ollama_client.status",return_value={"ready":True}):
            self.assertIsNone(await suggest_app("app to browse",Mock(busy=asyncio.Lock()), self.r.session.options))
