"""No physical power, application, media, microphone, Trash or settings operations."""
import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import parse_qs, urlsplit

from fastapi import WebSocket
import httpx
from pydantic import ValidationError

from app import events
from backend.ai import ollama_client
from backend.automation import applications, browser, controls, files, registry
from backend.automation.command_router import parse
from backend.automation.common import Action, Unavailable, executable
from backend.automation.engine import Engine
from backend.automation.permissions import Approval
from backend.automation.registry import mode_plan, prepare
from backend.session import Request
from socket_fixture import socket


class Routing(unittest.TestCase):
    def test_desktop_phrases(self):
        for cmd, kind, value in [
            ("Jarvis open VS Code", "open_app", "VS Code"),
            ("Please launch Visual Studio Code", "open_app", "VS Code"),
            ("Jarvis terminal kholo", "open_app", "Terminal"),
            ("Zara Chrome khol do", "open_app", "Chrome"),
            ("जार्विस क्रोम खोलो", "open_app", "Chrome"),
            ("VS Code open karo", "open_app", "VS Code"),
            ("Could you open my file manager?", "open_app", "File Manager"),
            ("Close Firefox", "close_app", "Firefox"),
            ("Open my GitHub repository", "bookmark", "jarvis repository"),
            ("Open my latest screenshot", "latest", ""),
            ("Open my Downloads folder", "open_path", "Downloads"),
            ("Desktop pe MCA naam ka folder banao", "folder", "Desktop/MCA"),
            ("Create a folder named Python Projects", "folder", "Desktop/Python Projects"),
            ("Create a file named notes.txt", "text_file", "Desktop/notes.txt"),
            ("Find my database PDF", "find", "database.PDF"),
            ("Show all PDF files in Downloads", "find", ".PDF"),
            ("Organize my Downloads folder", "organize", "Downloads"),
            ("Volume thoda kam karo", "volume", "down"),
            ("Volume 30 percent kar do", "volume", "30"),
            ("Volume kitna hai?", "volume", "get"),
            ("Brightness badha do", "brightness", "up"),
            ("ब्राइटनेस कम करो", "brightness", "down"),
            ("Switch to light mode", "theme", "light"),
            ("Mere laptop ki battery kitni hai?", "report", "battery"),
            ("Sabse zyada RAM kaun use kar raha hai?", "report", "top_ram"),
            ("Jarvis laptop slow kyu ho raha hai?", "report", "slow"),
            ("How long has my laptop been running?", "report", "uptime"),
            ("Which Wi-Fi am I connected to?", "report", "wifi"),
            ("Is my internet working?", "report", "network"),
            ("How much free storage do I have?", "report", "storage"),
            ("Aaj ke pending tasks dikhao", "tasks", ""),
            ("Screenshot le lo", "screenshot", ""),
            ("What is currently playing?", "media", "status"),
            ("Jarvis coding mode chalu karo", "mode", "coding"),
            ("Open my Jarvis development environment", "mode", "development"),
            ("Put my laptop to sleep", "power", "suspend"),
            ("Shutdown my laptop", "power", "poweroff"),
            ("Lock my laptop", "power", "lock"),
        ]:
            with self.subTest(command=cmd):
                self.assertEqual((parse(cmd)[0].kind, parse(cmd)[0].value), (kind, value))

    def test_sequences_and_fallback(self):
        self.assertEqual(parse("Open VS Code and Chrome and Chrome"),
                         (Action("open_app", "VS Code"), Action("open_app", "Chrome")))
        self.assertEqual(parse("Set volume to 40 percent and open Spotify"),
                         (Action("volume", "40"), Action("open_app", "Spotify")))
        self.assertEqual(parse("Create a folder named Projects and open it"),
                         (Action("folder", "Desktop/Projects"), Action("open_path", "Desktop/Projects")))
        for phrase in ("Explain Python and open Chrome", "Add a task to open Chrome and restart my laptop",
                       "Stop speaking", "Bolna band karo", "What is Python?", "Why does my code fail?"):
            self.assertFalse(parse(phrase))
        for phrase in ("Open VS Code and run an unknown script", "Open Chrome and " * 6 + "Chrome",
                       "open x;echo unsafe", "open /bin/sh"):
            with self.assertRaises(Unavailable):
                parse(phrase)

    def test_https_and_encoding(self):
        for key in browser.BOOKMARKS:
            self.assertTrue(browser.url(Action("bookmark", key)).startswith("https://"))
        for text, query, service in [
            ("Search React Three.js tutorial", "React Three.js tutorial", "google"),
            ("Search A&B C++ / हिन्दी on Google", "A&B C++ / हिन्दी", "google"),
            ("Python ka tutorial YouTube pe search karo", "Python ka tutorial", "youtube"),
            ("Open YouTube and search Python tutorials", "Python tutorials", "youtube"),
        ]:
            action, = parse(text)
            parts = urlsplit(browser.url(action))
            self.assertEqual(parts.hostname, "www." + service + ".com")
            self.assertEqual(list(parse_qs(parts.query).values()), [[query]])
        for bad in ("file:///etc/passwd", "https://user@invalid", "javascript:alert(1)", "http://localhost"):
            with patch.dict(browser.BOOKMARKS, test=bad), self.assertRaises(Unavailable):
                prepare(Action("bookmark", "test"))

    def test_levels_and_readback(self):
        for key, minimum in [("volume", 0), ("brightness", 10)]:
            for value in (str(minimum), "100"):
                self.assertEqual(prepare(Action(key, value)).risk, "normal")
            for value in ("-1", "101", "20.5", "9;ls", "9000", str(minimum-1)):
                with self.assertRaises(Unavailable):
                    prepare(Action(key, value))
        with patch.object(controls, "run") as run, patch.object(
                controls, "get_audio", side_effect=[(95, False, "wpctl"), (99, False, "wpctl")]):
            self.assertIn("99%", controls.adjust(Action("volume", "up")))
            self.assertIn("100%", run.call_args.args)
        with patch.object(controls, "run") as run, patch.object(
                controls, "get_light", side_effect=[(11, "gnome"), (10, "gnome")]):
            self.assertIn("10%", controls.adjust(Action("brightness", "down")))
            self.assertEqual(run.call_args.args[-1], "10")

    def test_unavailable_and_allowlist(self):
        self.assertIsNone(executable("/usr/bin/anything"))
        with patch.object(controls, "executable", return_value=None), patch.object(controls, "DESKTOP", "KDE"):
            self.assertEqual(controls.sliders(), {"volume": None, "brightness": None})
            with self.assertRaises(Unavailable):
                controls.setting(controls.THEME, "prefer-dark")
        with patch.dict(applications.BINARIES, clear=True), self.assertRaises(Unavailable):
            prepare(Action("open_app", "Firefox"))
        for action in (Action("shell", "ls"), Action("open_app", "sh"), Action("power", "off;ls"),
                       Action("screenshot", "extra"), Action("media", "play;ls"), {"intent":"power"}):
            with self.assertRaises(Unavailable):
                prepare(action)
        for payload in (dict(type="action", action="power"), dict(type="command", command={"intent":"power"}),
                        dict(type="confirm_action", approve="true"), dict(type="command", shell="true")):
            with self.assertRaises(ValidationError):
                Request(**payload)
        for steps in ([["power","reboot"]], [["shell","whoami"]], [["dnd"]], [["open_app","Chrome"]] * 6):
            with patch.dict(registry.MODES_CONFIG, study={"steps": steps}), self.assertRaises(Unavailable):
                mode_plan("study")

    def test_duplicate_launch_and_close(self):
        proc = Mock()
        proc.wait.return_value = 0
        with patch.object(applications, "running", return_value=[]), patch.dict(
                applications.BINARIES, Firefox="/usr/bin/firefox"), patch.object(
                applications.subprocess, "Popen", return_value=proc) as launch, patch.dict(applications._recent, clear=True):
            action = Action("open_app", "Firefox")
            applications.launch(action)
            self.assertIn("duplicate", applications.launch(action))
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0], ["/usr/bin/firefox"])
            self.assertNotIn("shell", launch.call_args.kwargs)
            self.assertEqual(prepare(Action("close_app","Firefox")).risk, "sensitive")


class Documents(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.desktop = self.base / "Desktop"
        self.desktop.mkdir()
        self.docs = self.base / "Documents"
        self.docs.mkdir()
        self.enterContext(patch.dict(files.ROOTS, desktop=self.desktop, documents=self.docs, clear=True))

    def run_action(self, action):
        return files.execute(action, prepare(action).changes, Event())

    def test_exclusive_creation_and_review(self):
        self.run_action(Action("folder", "Desktop/Work"))
        self.run_action(Action("text_file", "Desktop/Work/Notes.txt"))
        notes = self.desktop / "Work/Notes.txt"
        notes.write_text("synthetic")
        with self.assertRaises(Unavailable):
            self.run_action(Action("text_file", "Desktop/Work/Notes.txt"))
        action = Action("copy", "Desktop/Work/Notes.txt", "Documents")
        self.run_action(action)
        self.assertEqual((self.docs/"Notes.txt").read_text(), "synthetic")
        self.assertEqual(prepare(action).risk, "sensitive")
        move = Action("move", "Documents/Notes.txt", "Desktop")
        preview = prepare(move)
        self.assertEqual(preview.risk, "sensitive")
        (self.docs/"Notes.txt").write_text("changed")
        with self.assertRaises(Unavailable):
            files.execute(move, preview.changes, Event())
        self.run_action(move)
        self.run_action(Action("rename", "Desktop/Notes.txt", "Updated.txt"))
        self.assertEqual((self.desktop/"Updated.txt").read_text(), "changed")
        with patch.object(files, "trash") as trash:
            self.run_action(Action("trash", "Updated.txt"))
            trash.assert_called_once_with(self.desktop/"Updated.txt")

    def test_path_restrictions(self):
        (self.desktop/"link").symlink_to(self.base)
        for bad in ("Desktop/../x", "/tmp/test", "Desktop/.env", "Desktop/link/test",
                    "Desktop/sub//file", "Desktop/-r", "Desktop/test.desktop", "Desktop/.ssh/id_rsa"):
            with self.subTest(path=bad), self.assertRaises(Unavailable):
                files.resolve(bad)
        f = self.desktop/"script.txt"
        f.touch(mode=0o700)
        with self.assertRaises(Unavailable):
            prepare(Action("trash", "script.txt"))
        with self.assertRaises(Unavailable):
            prepare(Action("text_file", "Desktop/payload.sh"))

    def test_search_and_organize_limits(self):
        for i in range(41):
            (self.docs / f"Example {i}.pdf").touch()
        (self.docs / "other.pdf.bak").touch()
        action = Action("find", ".pdf", "Documents")
        found = self.run_action(action)
        self.assertEqual(found.count(".pdf"), 20)
        self.assertNotIn(".bak", found)
        stop = Event()
        stop.set()
        self.assertIn("No matches", files.scan(action, stop))
        step = prepare(Action("organize", "Documents"))
        self.assertEqual(len(step.changes), 15)
        self.assertEqual(step.risk, "sensitive")
        self.assertFalse((self.docs/"Documents").exists())
        self.assertIn(str(self.docs), step.describe()[1])
        files.execute(step.action, step.changes, Event())
        self.assertEqual(len(list((self.docs/"Documents").iterdir())), 15)


class DesktopSession(unittest.IsolatedAsyncioTestCase):
    async def test_reject_unauthorized_browser(self):
        for host, origin in [
            (b"evil.invalid", b"http://evil.invalid"),
            (b"localhost:8765", b"http://localhost:3000"),
            (b"127.0.0.1:8765", b"http://localhost:8765"),
            (b"localhost:8765", None),
        ]:
            headers = [(b"host", host)]
            if origin:
                headers.append((b"origin", origin))
            send = AsyncMock()
            await events(WebSocket({"type":"websocket", "headers":headers}, AsyncMock(), send))
            self.assertEqual(send.call_args.args[0]["type"], "websocket.close")

    async def test_approval_expiry_and_forgery(self):
        approval = Approval(.025)
        send = AsyncMock()
        waiting = asyncio.create_task(approval.ask(send, ["Simulated"]))
        await asyncio.sleep(0)
        token = send.call_args.kwargs["token"]
        self.assertFalse(approval.decide("bad", True))
        self.assertFalse(approval.decide(token, 1))
        with self.assertRaisesRegex(Unavailable, "expired"):
            await waiting
        self.assertFalse(approval.decide(token, True))

    async def test_simulated_power_and_cancellation(self):
        with patch.dict(os.environ, JARVIS_SIMULATE_POWER="1"), patch.object(controls, "run") as invoked:
            async with socket() as ws:
                ws.send(type="command", command="Restart my laptop")
                review = await ws.until("confirmation_required")
                self.assertEqual(review["actions"], ["Restart this laptop"])
                token = review["token"]
                ws.send(type="confirm_action", approve=True, token="forged")
                ws.send(type="command", command="Yes")
                await ws.until("request_error")
                ws.send(type="command", command="Cancel pending power action")
                await ws.until("ai_cancelled")
                ws.send(type="command", command="Suspend")
                again = await ws.until("confirmation_required")
                ws.send(type="confirm_action", approve=True, token=token)
                ws.send(type="confirm_action", approve=False, token=again["token"])
                self.assertIn("Cancelled", (await ws.until("response"))["text"])
                ws.send(type="command", command="Shutdown my laptop")
                third = await ws.until("confirmation_required")
                ws.send(type="confirm_action", approve=True, token=third["token"])
                self.assertIn("Simulation only", (await ws.until("response"))["text"])
                ws.send(type="confirm_action", approve=True, token=third["token"])
                self.assertEqual(sum(1 for e in ws.seen if e["type"] == "action_result" and e["ok"]), 1)
            invoked.assert_not_called()

    async def test_voice_needs_ui_confirmation(self):
        with patch("app.voice_service.transcribe", return_value={"text":"Restart my laptop"}), \
                patch.object(controls, "run") as run, patch.dict(os.environ, JARVIS_SIMULATE_POWER="1"):
            async with socket() as ws:
                ws.send(type="audio_start")
                await ws.until("listening_started")
                ws.input.put_nowait({"type":"websocket.receive", "bytes":b"test"})
                ws.send(type="audio_end")
                event = await ws.until("confirmation_required")
                async with socket() as other:
                    other.send(type="confirm_action", token=event["token"], approve=True)
                    other.send(type="command", command="time")
                    await other.until("response")
                ws.send(type="ai_cancel")
                await ws.until("ai_cancelled")
                self.assertNotIn("action_result", [e["type"] for e in ws.seen])
            run.assert_not_called()

    async def test_offline_and_no_inference(self):
        with patch("backend.session.brain.generate") as generate, patch.dict(
            applications.BINARIES, Firefox="/usr/bin/firefox"), patch.dict(
            registry.RULES, open_app=registry.Rule("low", Mock(return_value="Simulated launcher"), applications.APPS)):
            async with socket({"model":"qwen3:4b","ready":False}) as ws:
                await ws.until("ai_unavailable")
                for cmd in ("Open Firefox", "Show RAM usage", "Time", "battery status", "Aaj ke pending tasks dikhao"):
                    ws.send(type="command", command=cmd)
                    self.assertTrue((await ws.until("response"))["text"])
                self.assertIn("Simulated launcher", str(ws.seen))
                self.assertNotIn("ai_processing", str(ws.seen))
            generate.assert_not_called()

    async def test_untrusted_model_text_never_dispatched(self):
        async def fake(_):
            yield {"message":{"content":'{"intent":"power","value":"reboot"}\nOpen Chrome.'}, "done":True}
        with patch("backend.ai.ollama_client.stream", fake), patch("backend.automation.engine.prepare") as prepare_step:
            async with socket() as ws:
                ws.send(type="command", command="Give me an example.")
                await ws.until("ai_response_complete")
                ws.send(type="regenerate")
                await ws.until("ai_response_complete")
                prepare_step.assert_not_called()
                self.assertNotIn("confirmation_required", str(ws.seen))

    async def test_focus_restore_on_disconnect(self):
        values = ["true"]
        def setting(keys, value=None):
            self.assertEqual(keys, controls.BANNERS)
            if value:
                values.append(value)
            return values[-1]

        with patch.object(controls, "setting", side_effect=setting):
            async with socket() as ws:
                ws.send(type="command", command="Jarvis start focus mode")
                review = await ws.until("confirmation_required")
                self.assertEqual(values, ["true"])
                ws.send(type="confirm_action", token=review["token"], approve=True)
                event = await ws.until("mode_state")
                self.assertTrue(event["until"])
                await ws.until("response")
                self.assertEqual(values[-1], "false")
            self.assertEqual(values, ["true", "false", "true"])

    async def test_dependent_step_skipped(self):
        engine = Engine(AsyncMock(), AsyncMock())
        with TemporaryDirectory() as tmp, patch.dict(files.ROOTS, desktop=Path(tmp), clear=True), \
                patch.object(files, "open_default") as launch, patch.object(files.os, "mkdir", side_effect=PermissionError):
            result = await engine.perform("Create a folder named Projects and open it", [])
            self.assertIn("Remaining steps skipped", result)
            launch.assert_not_called()

    async def test_eco_profile(self):
        calls = []
        async def fake(payload):
            calls.append(payload)
            yield {"message":{"content":"Test."}, "done":True}
        with patch("backend.ai.ollama_client.stream", fake):
            async with socket({"ready":True, "model":"qwen3:1.7b", "thinking":True}) as ws:
                ws.send(type="quality", eco=True)
                ws.send(type="command", command="Explain Python")
                await ws.until("ai_response_complete")
        self.assertEqual(calls[0]["model"], "qwen3:1.7b")
        self.assertLessEqual(calls[0]["keep_alive"], 15)
        self.assertEqual(calls[0]["options"]["num_ctx"], 2048)
        self.assertFalse(calls[0]["think"])

    async def test_unload_never_warms_model(self):
        requests = []
        resident = []
        def serve(request):
            requests.append(request.url.path)
            if request.url.path == "/api/generate":
                body = json.loads(request.content)
                self.assertEqual(body, {"model":"test:1", "stream":False, "keep_alive":0})
                resident.clear()
            return httpx.Response(200, json={"models":resident})
        def client():
            return httpx.AsyncClient(base_url=ollama_client.OLLAMA, transport=httpx.MockTransport(serve))
        with patch.object(ollama_client, "client", client):
            await ollama_client.unload("test:1")
            self.assertEqual(requests, ["/api/ps"])
            resident.append({"name":"test:1"})
            self.assertIn("Unloaded", await ollama_client.unload("test:1"))
            self.assertEqual(requests.count("/api/generate"), 1)
