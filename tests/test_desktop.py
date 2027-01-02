"""Phase 6 safety and routing regressions. All desktop effects are simulated."""
import asyncio
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import WebSocket

import app
from backend.automation import applications, browser, controls, files, permissions, registry, screen
from backend.automation.command_router import parse
from backend.automation.common import Action, Unavailable
from backend.automation.engine import Engine
from socket_fixture import socket


class Commands(unittest.TestCase):
    def test_request_examples(self):
        for phrase, expected in [
            ("Chrome chalu karo", Action("open_app", "Chrome")),
            ("Hello Jarvis, zara Chrome khol do", Action("open_app", "Chrome")),
            ("Battery percentage batao", Action("report", "battery")),
            ("Open Documents/Notes and Examples.txt", Action("open_path", "Documents/Notes and Examples.txt")),
            ("Jarvis please open my JARVIS GitHub repository", Action("bookmark", "jarvis repository")),
            ("Google par normalization search karo", Action("search", "normalization", "google")),
            ("Python ka tutorial YouTube pe search karo", Action("search", "Python ka tutorial", "youtube")),
            ("Open YouTube and search SQL and Python", Action("search", "SQL and Python", "youtube")),
            ("Volume thoda badhao", Action("volume", "up")),
            ("What is my current volume?", Action("volume", "get")),
            ("Enable light mode", Action("theme", "light")),
            ("Enable dark mode", Action("theme", "dark")),
            ("Sabse zyada memory kaun use kar raha hai?", Action("report", "top_ram")),
            ("Jarvis mera laptop slow kyu hai?", Action("report", "slow")),
            ("How much storage is available?", Action("report", "storage")),
            ("Internet chal raha hai kya?", Action("report", "network")),
            ("Music band karo", Action("media", "Stop")),
            ("Music resume karo", Action("media", "Play")),
            ("Open my development environment", Action("mode", "development")),
            ("Jarvis eco mode chalu karo", Action("mode", "eco")),
            ("Jarvis return to normal mode", Action("mode", "normal")),
            ("इको मोड चालू करो", Action("mode", "eco")),
            ("Cancel shutdown", Action("cancel_power")),
            ("Create a file named My SQL and C++.txt in Documents", Action("text_file", "Documents/My SQL and C++.txt")),
            ("Open Pictures", Action("open_path", "Pictures")),
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(parse(phrase), (expected,))
        self.assertEqual(parse("Open File Manager and Chrome"),
                         (Action("open_app", "File Manager"), Action("open_app", "Chrome")))
        self.assertEqual(parse("Open GitHub and show my system status"),
                         (Action("bookmark", "github"), Action("report", "system")))
        self.assertEqual(parse("Chrome kholo aur YouTube pe Python search karo"),
                         (Action("open_app", "Chrome"), Action("search", "Python", "youtube")))

    def test_config_cannot_inject_launchers_or_modes(self):
        for program in ("bash", "sudo", "python3", "sh -c", "/usr/bin/firefox", "code"):
            self.assertEqual(applications.approved_apps({"Firefox": [[program], []]}), {})
        for name, entry in [
            ("focus", {"steps": [["dnd"]]}),
            ("coding", {"steps": [["profile", "eco"]]}),
            ("eco", {"steps": [["open_app", "Firefox"]]}),
        ]:
            with patch.dict(registry.MODES_CONFIG, {name: entry}), self.assertRaises(Unavailable):
                registry.mode_plan(name)
        for value in (None, 42, ["Chrome"], "X\nRestart my laptop"):
            with self.assertRaises(Unavailable):
                registry.prepare(Action("open_app", value))

    def test_explicit_http_bookmark_and_invalid_schemes(self):
        for address in ("http://example.org/docs", "https://example.org/learn?q=1"):
            with patch.dict(browser.BOOKMARKS, demo=address):
                self.assertEqual(browser.url(Action("bookmark", "demo")), address)
        for address in ("file:///tmp/test", "http://127.0.0.1", "http://x.local", "https://user:pass@x.org",
                        "data:text/html,hello", "https://a.example:8123/", "javascript:void(0)"):
            with patch.dict(browser.BOOKMARKS, demo=address), self.assertRaises(Unavailable):
                registry.prepare(Action("bookmark", "demo"))

    def test_permissions_and_readback(self):
        for command in ("Enable dark mode", "Lock my laptop", "Restart my laptop", "Suspend", "Shutdown"):
            self.assertEqual(registry.prepare(parse(command)[0]).risk, "sensitive")
        with patch.object(controls, "run"), patch.object(controls, "get_audio", return_value=(50,False,"wpctl")):
            for value in ("mute", "90"):
                with self.assertRaises(Unavailable):
                    controls.adjust(Action("volume", value))

    def test_cancel_copy_and_skip_build_trees(self):
        with TemporaryDirectory() as tmp, patch.dict(files.ROOTS, desktop=Path(tmp), clear=True):
            base = Path(tmp)
            (base / "Source.txt").write_bytes(b"x" * 300_000)
            (base / "Dest.txt").write_text("keep me")
            step = registry.prepare(Action("copy", "Source.txt", "Dest.txt"))
            self.assertEqual(step.risk, "sensitive")
            stop = Event()
            stop.set()
            with patch.object(files, "trash") as trash, self.assertRaises(Unavailable):
                files.apply("copy", step.changes[0], stop)
            trash.assert_not_called()
            self.assertEqual((base / "Dest.txt").read_text(), "keep me")
            for name in ("build", "node_modules", "target", "dist", ".git", ".venv"):
                (base / name).mkdir()
                (base / name / "Ignored.txt").touch()
            self.assertNotIn("Ignored", files.scan(Action("find", ".txt"), Event()))
            for name in ("Mystery/notes.txt", "Desktop/../../test", "Desktop/notes.key"):
                with self.assertRaises(Unavailable):
                    files.resolve(name)

    def test_socket_owner(self):
        for uid, expected in ((os.getuid(), True), (os.getuid()+1, False)):
            row = f"0: 0100007F:C000 0100007F:223D 01 0 0 0 {uid} 0 123"
            with patch.object(Path, "open", side_effect=lambda: StringIO(row)):
                self.assertEqual(permissions.same_user(("127.0.0.1", 49152)), expected)
        self.assertFalse(permissions.same_user(None))
        self.assertFalse(permissions.same_user(("192.0.2.3", 49152)))


class Sessions(unittest.IsolatedAsyncioTestCase):
    async def test_other_linux_user_denied_even_with_correct_origin(self):
        headers = [(b"host", b"127.0.0.1:8765"), (b"origin", b"http://127.0.0.1:8765")]
        with patch("app.same_user", return_value=False), patch("app.Session") as session:
            send = AsyncMock()
            ws = WebSocket({"type":"websocket", "headers":headers, "client":("127.0.0.1", 49152)}, AsyncMock(), send)
            await app.events(ws)
            session.assert_not_called()
            self.assertEqual(send.await_args.args[0]["code"], 1008)

    async def test_eco_and_normal_change_actual_session(self):
        payloads = []
        async def model(payload):
            payloads.append(payload)
            yield {"message":{"content":"Visible answer."}, "done":True}
        opts = {"model":"qwen3:4b", "context":4096}
        with patch("backend.ai.ollama_client.stream", model), patch("backend.ai.ollama_client.unload", return_value="Released.") as unload:
            async with socket() as ws:
                ws.send(type="command", command="What is Linux?", options=opts)
                await ws.until("ai_response_complete")
                for index, (mode, model_name) in enumerate([("enable eco mode","qwen3:1.7b"), ("return to normal mode","qwen3:4b")]):
                    ws.send(type="command", command=mode, options=opts)
                    review = await ws.until("confirmation_required")
                    self.assertEqual(len(payloads), index+1)
                    ws.send(type="confirm_action", approve=True, token=review["token"])
                    self.assertEqual((await ws.until("profile"))["eco"], index == 0)
                    await ws.until("response")
                    ws.send(type="command", command="What is Python?", options=opts)
                    await ws.until("ai_response_complete")
                    self.assertEqual(payloads[-1]["model"], model_name)
                    self.assertEqual(payloads[-1]["options"]["num_ctx"], 2048 if index == 0 else 4096)
            unload.assert_awaited_once_with("qwen3:4b")

    async def test_cancel_shutdown_and_stale_approval(self):
        power = Mock()
        rule = registry.Rule("sensitive", power, registry.POWER)
        with patch.dict(registry.RULES, power=rule), patch("backend.session.brain.generate") as generate:
            async with socket() as ws:
                ws.send(type="command", command="Shutdown my laptop")
                token = (await ws.until("confirmation_required"))["token"]
                ws.send(type="command", command="Cancel shutdown")
                await ws.until("ai_cancelled")
                ws.send(type="confirm_action", token=token, approve=True)
                ws.send(type="command", command="Cancel shutdown")
                self.assertIn("No pending", (await ws.until("response"))["text"])
            power.assert_not_called()
            generate.assert_not_called()

    async def test_all_basic_requests_bypass_ollama(self):
        # Replace the registry handlers themselves so no hardware or apps are touched.
        mocked = {key: registry.Rule(entry.risk, Mock(return_value="Simulated"), entry.choices)
                  for key, entry in registry.RULES.items() if entry.handler}
        mocked["screenshot"] = registry.Rule("normal", AsyncMock(return_value="Simulated screenshot"))
        with (TemporaryDirectory() as tmp, patch.dict(files.ROOTS, desktop=Path(tmp), downloads=Path(tmp), clear=True),
              patch.dict(registry.RULES, mocked), patch.dict(applications.BINARIES, {"Chrome":"mock","VS Code":"mock"}),
              patch("backend.session.brain.generate") as generate):
            async with socket({"ready":False}) as ws:
                for command in ("Open Chrome", "Open VS Code", "Increase volume", "Show battery percentage",
                                "Take screenshot", "Open Downloads", "Show memory usage",
                                "Chrome kholo aur YouTube pe Python search karo", "Open GitHub and show my system status"):
                    ws.send(type="command", command=command)
                    await ws.until("response")
                self.assertEqual(mocked["open_app"].handler.call_count, 3)
                self.assertEqual(mocked["screenshot"].handler.call_count, 1)
                self.assertEqual(mocked["search"].handler.call_count, 1)
                self.assertNotIn("ai_processing", {e["type"] for e in ws.seen})
            generate.assert_not_called()

    async def test_queued_steps_cancel(self):
        started = Event()
        release = Event()
        def first(_):
            started.set()
            release.wait(2)
            return "simulated"
        second = Mock()
        with patch.dict(registry.RULES, volume=registry.Rule("normal", first), bookmark=registry.Rule("low", second)):
            engine = Engine(AsyncMock(), AsyncMock())
            request = asyncio.create_task(engine.perform("Set volume to 40 and open GitHub", []))
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            request.cancel()
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await request
            second.assert_not_called()

    async def test_screenshot_helper_and_latest(self):
        async def portal(*args, **kwargs):
            Path(args[-1]).write_bytes(b"synthetic capture")
            return Mock(wait=AsyncMock(return_value=0), returncode=0)
        with (TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)),
              patch.object(asyncio, "create_subprocess_exec", side_effect=portal),
              patch.object(screen, "open_default") as opened):
            result = await screen.screenshot(Action("screenshot"))
            self.assertIn("Pictures/JARVIS/JARVIS-", result)
            screen.latest(Action("latest"))
            opened.assert_called_once()

    async def test_expiry_before_later_sensitive_step(self):
        engine = Engine(AsyncMock(), AsyncMock())
        # The first (read-only) step exhausted the review window.
        engine.approval.ask = AsyncMock(return_value=0.01)
        first, theme = Mock(return_value="Simulated browser"), Mock()
        with patch.dict(registry.RULES, bookmark=registry.Rule("low", first),
                        theme=registry.Rule("sensitive", theme, {"dark", "light"})):
            answer = await engine.perform("Open GitHub and enable dark mode", [])
        engine.approval.ask.assert_awaited_once()
        first.assert_called_once()
        theme.assert_not_called()
        self.assertIn("Approval expired", answer)

    async def test_cancel_stops_only_one_shot_portal(self):
        waiting = asyncio.Event()
        child = Mock(returncode=None)

        async def wait():
            if child.returncode is None:
                waiting.set()
                await asyncio.Future()
            return child.returncode

        child.wait = wait
        child.terminate.side_effect = lambda: setattr(child, "returncode", -15)
        with (TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)),
              patch.object(asyncio, "create_subprocess_exec", return_value=child)):
            request = asyncio.create_task(screen.screenshot(Action("screenshot")))
            await asyncio.wait_for(waiting.wait(), 1)
            request.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await request
            child.terminate.assert_called_once()
            child.kill.assert_not_called()
            self.assertFalse(list(Path(tmp).rglob("*.png")))
