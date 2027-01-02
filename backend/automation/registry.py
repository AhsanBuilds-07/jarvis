"""Capabilities are registered here, never provided by a model or network client."""
from dataclasses import dataclass

from backend.config.settings import ROOT
from . import applications, browser, controls, files, monitor, screen
from .command_router import MEDIA, MODES, POWER, REPORT
from .common import Action, Unavailable, config, run

MODES_CONFIG = config("automation_modes")
MODE_ALLOWED = {"open_path", "open_app", "bookmark", "project_code", "project_terminal",
                "tasks", "git_status", "health", "dnd"}


def git_status(_):
    # Fixed repository and read-only Git operation. No user-supplied arguments or hooks.
    text = run("git", "--no-optional-locks", "-c", "core.fsmonitor=false", "status",
               "--short", "--branch", "--untracked-files=no", cwd=ROOT)
    return "JARVIS Git · " + "\n".join(text.splitlines()[:12])


@dataclass(frozen=True)
class Rule:
    risk: str
    handler: object
    choices: object = None


# Specialized async and stateful handlers run in the session's Engine.
RULES = {
    "open_app": Rule("low", applications.launch, applications.APPS),
    "close_app": Rule("sensitive", applications.close, applications.APPS),
    "project_code": Rule("low", applications.launch),
    "project_terminal": Rule("low", applications.launch),
    "bookmark": Rule("low", browser.browse, browser.BOOKMARKS),
    "search": Rule("normal", browser.browse),
    "report": Rule("low", monitor.report, REPORT),
    "media": Rule("normal", controls.media, MEDIA),
    "power": Rule("sensitive", controls.power, POWER),
    "theme": Rule("sensitive", controls.theme, {"dark", "light"}),
    "volume": Rule("normal", controls.adjust),
    "brightness": Rule("normal", controls.adjust),
    "screenshot": Rule("normal", screen.screenshot),
    "latest": Rule("low", screen.latest),
    "git_status": Rule("low", git_status),
    "cancel_power": Rule("low", lambda _: "No pending JARVIS power confirmation in this tab."),
    "health": Rule("low", lambda _: "JARVIS is running. This request reached the local backend."),
    "tasks": Rule("low", None),
    "unload": Rule("normal", None),
    "end_mode": Rule("normal", None),
    "profile": Rule("normal", None, {"eco", "normal"}),
    "dnd": Rule("sensitive", None),
    **{k: Rule("low", files.execute) for k in files.READ},
    **{k: Rule("normal" if k in {"folder","text_file","copy"} else "sensitive", files.execute)
       for k in files.WRITE},
}


@dataclass(frozen=True)
class Step:
    action: Action
    risk: str
    changes: tuple

    def describe(self):
        title = self.action.describe()
        if self.action.kind == "power":
            title = {"reboot":"Restart this laptop", "suspend":"Suspend this laptop",
                     "poweroff":"Shut down this laptop", "lock":"Lock this screen"}[self.action.value]
        elif self.action.kind == "profile":
            title = ("Reduce rendering and monitoring, use 1.7B, release the idle chat model"
                     if self.action.value == "eco" else "End the active mode and restore normal performance")
        elif self.action.kind == "dnd":
            title = "Enable Do Not Disturb until Focus ends"
        elif self.action.kind == "close_app":
            title += " · Unsaved work may be lost"
        return [title] + [item.preview() for item in self.changes]


def prepare(action):
    if (not isinstance(action, Action) or not isinstance(action.kind, str) or action.kind not in RULES
            or not all(isinstance(s, str) and len(s) <= 1000 and s.isprintable() for s in (action.value, action.target))):
        raise Unavailable("Unregistered desktop operation.")
    rule = RULES[action.kind]
    if rule.choices is not None and action.value not in rule.choices:
        raise Unavailable("Unrecognized action parameter.")
    if action.kind in {"volume","brightness"}:
        controls.level(action)
    elif action.kind in {"bookmark","search"}:
        browser.url(action)
    elif action.kind in {"open_app", "close_app"} and action.value not in applications.BINARIES:
        raise Unavailable(f"{action.value} is unavailable. Check installed applications.")
    elif action.kind in {"find", "large", "recent"}:
        if action.target:
            files.resolve(action.target)
    elif action.kind not in files.READ | files.WRITE and rule.choices is None and action.value:
        raise Unavailable("Unexpected action parameter.")
    if action.target and action.kind not in {"search", "find", "recent", "large", "copy", "move", "rename"}:
        raise Unavailable("Unexpected action target.")
    changes = files.preview(action)
    risk = "sensitive" if any(c.existing for c in changes) else rule.risk
    if action.kind in {"volume", "brightness"} and action.value == "get":
        risk = "low"
    return Step(action, risk, changes)


def mode_plan(name):
    entry = MODES_CONFIG.get(name)
    if name not in MODES or not isinstance(entry, dict) or set(entry) - {"steps", "minutes"}:
        raise Unavailable("Unknown mode or invalid configuration.")
    minutes = entry.get("minutes", 0)
    steps = entry.get("steps")
    if (type(minutes) is not int or not 0 <= minutes <= 180 or
            not isinstance(steps, list) or not 1 <= len(steps) <= 5):
        raise Unavailable("Use at most five mode steps and a timer of up to 180 minutes.")
    if name in {"eco", "normal"}:
        if steps != [["profile", name]] or minutes:
            raise Unavailable("Performance modes only accept their matching profile.")
        return (Action("profile", name),), 0
    if name == "focus" and not minutes:
        raise Unavailable("Focus needs a nonzero timer to restore notifications.")
    plan = []
    for item in steps:
        if (not isinstance(item, list) or not 1 <= len(item) <= 2
                or not all(isinstance(s,str) and len(s) <= 150 for s in item)
                or item[0] not in MODE_ALLOWED or (item[0] == "dnd" and name != "focus")):
            raise Unavailable("This mode contains an unapproved step.")
        action = Action(*item)
        if action not in plan:
            plan.append(action)
    return tuple(plan), minutes
