"""Data shared by the parser, permission checks and desktop adapters."""
from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from backend.config.settings import ROOT

SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin:/snap/bin"


class Unavailable(Exception):
    """A safe, actionable explanation for the dashboard."""


@dataclass(frozen=True)
class Action:
    kind: str
    value: str = ""
    target: str = ""

    def describe(self):
        return " → ".join(filter(None, [self.kind.replace("_", " ").capitalize(), self.value, self.target]))


def config(name):
    path = ROOT / "backend" / "config" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=96)
def executable(name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]*", name):
        return None
    return shutil.which(name, path=SYSTEM_PATH)


def run(name, *args, timeout=3, cwd=None):
    """Only internal adapters choose program names and flags. No shell or terminal."""
    program = executable(name)
    if not program:
        raise Unavailable(f"{name} is unavailable. Check the Linux dependencies in README.md.")
    try:
        result = subprocess.run(
            [program, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=timeout, check=True, text=True, errors="replace", cwd=cwd,
            env={**os.environ, "LC_ALL": "C.UTF-8", "PATH": SYSTEM_PATH},
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        raise Unavailable(f"{name} could not complete the request. Check desktop support and permissions.") from None


def open_default(target):
    if executable("gio"):
        run("gio", "open", str(target), timeout=6)
    else:
        run("xdg-open", str(target), timeout=6)
