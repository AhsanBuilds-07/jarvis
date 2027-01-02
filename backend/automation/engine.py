"""One request at a time per dashboard. Confirm the entire plan before its first effect."""
import asyncio
from threading import Event
import time

from . import controls, files
from .command_router import parse
from .common import Unavailable
from .permissions import Approval
from .registry import RULES, mode_plan, prepare

_focus = asyncio.Lock()
_changes = asyncio.Lock()


class Engine:
    def __init__(self, send, unload):
        self.send, self.unload = send, unload
        self.approval = Approval()
        self.mode = None
        self.timer = None
        self.restore_banners = False
        self.stop = Event()

    async def finish_mode(self, notify=True):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        name, self.mode = self.mode, None
        message = f"{name.capitalize()} mode ended." if name else "No active mode."
        if name == "focus":
            try:
                if self.restore_banners and await asyncio.to_thread(controls.setting, controls.BANNERS) == "false":
                    await asyncio.to_thread(controls.setting, controls.BANNERS, "true")
            except Unavailable:
                message += " Check notification settings. Restoration failed."
            finally:
                self.restore_banners = False
                _focus.release()
        if notify and name:
            await self.send("mode_state", mode=None, message=message)
        return message

    async def start_mode(self, name, minutes):
        if self.mode:
            raise Unavailable("End the current mode first.")
        if name == "focus":
            if _focus.locked():
                raise Unavailable("Focus is already active in another tab.")
            await _focus.acquire()
        self.mode = name
        if minutes:
            loop = asyncio.get_running_loop()
            self.timer = loop.call_later(minutes * 60, lambda: asyncio.create_task(self.finish_mode()))
        await self.send("mode_state", mode=name, until=time.time()+minutes*60 if minutes else None)

    async def execute(self, step, tasks):
        action, kind = step.action, step.action.kind
        if kind == "tasks":
            names = [task.name for task in tasks if not task.done]
            return "Pending: " + "; ".join(names[:20]) if names else "No pending tasks."
        if kind == "unload":
            return await self.unload()
        if kind == "end_mode":
            return await self.finish_mode()
        if kind == "dnd":
            if self.mode != "focus":
                raise Unavailable("Only Focus mode may adjust notifications.")
            if await asyncio.to_thread(controls.setting, controls.BANNERS) == "true":
                self.restore_banners = True
                await asyncio.to_thread(controls.setting, controls.BANNERS, "false")
            return "Do Not Disturb is enabled."
        handler = RULES[kind].handler
        args = (action, step.changes, self.stop) if handler == files.execute else (action,)
        return await asyncio.to_thread(handler, *args)

    async def perform(self, text, tasks):
        plan = parse(text)
        if not plan:
            return None
        if any(a.kind in {"power", "mode", "end_mode", "unload"} for a in plan) and len(plan) != 1:
            raise Unavailable("Request power, model unload and mode changes separately.")
        name, minutes = None, 0
        if plan[0].kind == "mode":
            name = plan[0].value
            plan, minutes = mode_plan(name)
        self.stop = Event()
        steps = await asyncio.to_thread(lambda: [prepare(a) for a in plan])
        if name or any(s.risk == "sensitive" for s in steps):
            lines = [f"Start {name} mode" + (f" · {minutes} minutes" if minutes else "")] if name else []
            await self.approval.ask(self.send, lines + [line for step in steps for line in step.describe()])
        reports = []
        try:
            if name:
                await self.start_mode(name, minutes)
            for step in steps:
                if self.stop.is_set():
                    break
                try:
                    if step.risk == "low":
                        result = await self.execute(step, tasks)
                    else:
                        async with _changes:
                            result = await self.execute(step, tasks)
                    ok = True
                except (Unavailable, OSError, ValueError, IndexError, KeyError) as exc:
                    result = str(exc) if isinstance(exc, Unavailable) else "Unavailable. Check paths and desktop permissions."
                    ok = False
                reports.append(result)
                await self.send("action_result", label=step.action.describe(), ok=ok, detail=result[:300])
                if not ok and not name:
                    if len(steps) > len(reports):
                        reports.append("Remaining steps skipped.")
                    break
            return "\n".join(reports)
        except asyncio.CancelledError:
            self.stop.set()
            if name and self.mode == name:
                await self.finish_mode()
            raise
