"""Registry-only launches and graceful desktop requests. No PID signalling."""
from configparser import ConfigParser, Error
import os
from pathlib import Path
import re
import subprocess
from threading import Lock
import time

from backend.config.settings import ROOT
from .common import Unavailable, config, executable, run

APPS = config("applications")
ALIASES = {}
BINARIES = {}
_recent = {}
_lock = Lock()
_children = []
COMM = {"Chrome": {"chrome"}, "VS Code": {"code"}, "Terminal": {"gnome-terminal-"},
        "LibreOffice": {"soffice.bin"}, "Firefox": {"firefox", "firefox-bin"}}
GAPP = {"Calculator": "org.gnome.Calculator", "Text Editor": "org.gnome.TextEditor",
        "System Monitor": "org.gnome.SystemMonitor", "File Manager": "org.gnome.Nautilus"}


def discover():
    for label, (programs, aliases) in APPS.items():
        for alias in [label, *aliases]:
            ALIASES[alias.casefold()] = label
        name = next((p for p in programs if executable(p)), None)
        if name:
            BINARIES[label] = executable(name)
    pgadmin = Path("/usr/pgadmin4/bin/pgadmin4")
    if pgadmin.is_file() and os.access(pgadmin, os.X_OK):
        BINARIES["pgAdmin"] = str(pgadmin)
    # Localized labels may alias known apps. Never evaluate Exec or read
    # executable paths from .desktop files, Downloads or search results.
    for app, ident in GAPP.items():
        ini = ConfigParser(interpolation=None, strict=False)
        try:
            ini.read(f"/usr/share/applications/{ident}.desktop", encoding="utf-8")
            if ini.has_section("Desktop Entry"):
                for key, value in ini.items("Desktop Entry"):
                    if key.startswith("name[") or key == "name":
                        ALIASES.setdefault(value.casefold(), app)
        except (Error, UnicodeError):
            continue


discover()


def processes():
    """Only inspect names of this user's processes, never their arguments."""
    with os.scandir("/proc") as entries:
        for entry in entries:
            if not entry.name.isdigit():
                continue
            try:
                if entry.stat().st_uid == os.getuid():
                    yield entry.name, Path(entry.path, "comm").read_text(errors="replace").strip()
            except OSError:
                continue


def running():
    names = {comm for _, comm in processes()}
    return [label for label, (bins, _) in APPS.items()
            if names.intersection({b[:15] for b in bins} | COMM.get(label, set()))]


def launch(action):
    label = {"project_code": "VS Code", "project_terminal": "Terminal"}.get(action.kind, action.value)
    program = BINARIES.get(label)
    if not program:
        raise Unavailable(f"{label} is not installed or has no approved launcher.")
    key = (label, action.kind)
    with _lock:
        _children[:] = [p for p in _children if p.poll() is None]
        if time.monotonic() - _recent.get(key, -100) < 4:
            return f"{label} was just requested. Skipped duplicate."
        if label in running() and action.kind == "open_app":
            return f"{label} is already running."
        args = [program]
        if action.kind == "project_code":
            args.extend(["--reuse-window", str(ROOT)])
        elif action.kind == "project_terminal":
            if program.endswith("gnome-terminal"):
                args.append("--working-directory=" + str(ROOT))
            elif program.endswith("konsole"):
                args.extend(["--workdir", str(ROOT)])
        if len(_children) >= 24:
            raise Unavailable("Launch limit reached. Use the existing application windows.")
        child = subprocess.Popen(args, cwd=ROOT if action.kind.startswith("project_") else Path.home(),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            if child.wait(timeout=.14) != 0:
                raise Unavailable(f"{label} did not accept the launch request.")
        except subprocess.TimeoutExpired:
            _children.append(child)
        _recent[key] = time.monotonic()
    return f"Launch requested for {label}."


def close(action):
    label = action.value
    if label not in running():
        raise Unavailable(f"No running {label} was detected.")
    ident = GAPP.get(label)
    if ident and executable("gapplication") and "quit" in run("gapplication", "list-actions", ident).split():
        run("gapplication", "action", ident, "quit")
    elif os.getenv("XDG_SESSION_TYPE") == "x11" and executable("wmctrl"):
        names = {b[:15] for b in APPS[label][0]} | COMM.get(label, set())
        pids = {pid for pid, comm in processes() if comm in names}
        windows = [line.split() for line in run("wmctrl", "-lp").splitlines()]
        targets = [row[0] for row in windows if len(row) > 2 and row[2] in pids
                   and re.fullmatch("0x[0-9a-fA-F]+", row[0])]
        if len(targets) != 1:
            raise Unavailable("No single matching window. Please close the intended window yourself.")
        run("wmctrl", "-ic", targets[0])
    else:
        raise Unavailable("This app has no supported graceful close here. Use its own window controls.")
    return f"Sent {label} a close request. Check for a save prompt."
