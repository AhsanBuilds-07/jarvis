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
    def __init__(self, send, unload, profile=None, *, guard=None, record=None):
        self.guard = guard
        self.record = record
        self.reviewed = set()
        self.profile = profile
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
        if kind == "profile":
            message = ""
            if action.value == "normal" and self.mode:
                message = await self.finish_mode() + " "
            return message + await self.profile(action.value == "eco")
        if kind == "end_mode":
            return await self.finish_mode()
        if kind == "dnd":
            if self.mode != "focus":
                raise Unavailable("Only Focus mode may adjust notifications.")
            state = await asyncio.to_thread(controls.setting, controls.BANNERS)
            if state not in {"true", "false"}:
                raise Unavailable("Cannot verify desktop notification settings.")
            if state == "true":
                self.restore_banners = True
                await self.blocking(controls.setting, controls.BANNERS, "false")
            return "Do Not Disturb is enabled."
        handler = RULES[kind].handler
        if kind == "screenshot":
            return await handler(action)
        args = (action, step.changes, self.stop) if handler == files.execute else (action,)
        if step.risk == "low":
            return await asyncio.to_thread(handler, *args)
        return await self.blocking(handler, *args)

    async def blocking(self, handler, *args):
        # A cancelled await cannot interrupt a system call. Keep changes serialized
        # until the current operation finishes, and stop the remaining steps.
        task = asyncio.create_task(asyncio.to_thread(handler, *args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            self.stop.set()
            await asyncio.gather(task, return_exceptions=True)
            raise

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
        await self.send("automation_processing")
        if any(a.kind in files.READ | files.WRITE for a in plan):
            steps = await asyncio.to_thread(lambda: [prepare(a) for a in plan])
        else:
            steps = [prepare(a) for a in plan]
        expires = None
        sensitive = any(s.risk == "sensitive" for s in steps)
        recipe = (name, plan, minutes)
        if sensitive or (name and recipe not in self.reviewed):
            lines = [f"Start {name} mode" + (f" · {minutes} minutes" if minutes else "")] if name else []
            expires = await self.approval.ask(self.send, lines + [line for step in steps for line in step.describe()])
            # The native assistant can reuse a reviewed, unchanged low-risk recipe
            # for this activation. Sensitive steps always need a new decision.
            if name and self.record and not sensitive:
                self.reviewed.add(recipe)
        reports = []
        try:
            if name and name not in {"eco", "normal"}:
                await self.start_mode(name, minutes)
                reports.append(f"{name.capitalize()} mode started." + (f" Timer: {minutes} minutes." if minutes else ""))
            for index, step in enumerate(steps):
                if self.stop.is_set():
                    break
                try:
                    if self.guard:
                        await self.guard(step)
                    if step.risk == "low":
                        result = await self.execute(step, tasks)
                    else:
                        if _changes.locked():
                            raise Unavailable("Another change is in progress. Try again when it finishes.")
                        async with _changes:
                            if expires and time.monotonic() >= expires:
                                raise Unavailable("Approval expired. Request a new review.")
                            result = await self.execute(step, tasks)
                    if self.record:
                        self.record(step.action, result)
                    ok = True
                except (Unavailable, OSError, ValueError, IndexError, KeyError) as exc:
                    result = str(exc) if isinstance(exc, Unavailable) else "Unavailable. Check paths and desktop permissions."
                    ok = False
                reports.append(result)
                await self.send("action_result", label=step.action.describe(), ok=ok, detail=result[:300])
                if not ok and not name:
                    skipped = steps[index + 1:]
                    if skipped:
                        reports.append("Remaining steps skipped.")
                        for other in skipped:
                            await self.send("action_result", label=other.action.describe(), ok=False,
                                            detail="Skipped after an earlier failure.")
                    break
            return "\n".join(reports)
        except asyncio.CancelledError:
            self.stop.set()
            if name and self.mode == name:
                await self.finish_mode()
            raise
