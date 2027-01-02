"""Desktop controls use short-lived, fixed-argument tools with readback."""
from functools import lru_cache
import json
import os
from pathlib import Path
import platform
import re
import time

from .applications import BINARIES
from .common import Unavailable, executable, run

DESKTOP = os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION", "unknown")
SESSION = os.environ.get("XDG_SESSION_TYPE", "unknown")
POWER = ("org.gnome.SettingsDaemon.Power", "/org/gnome/SettingsDaemon/Power",
         "org.gnome.SettingsDaemon.Power.Screen", "Brightness")
SINK = "@DEFAULT_AUDIO_SINK@"
PULSE = "@DEFAULT_SINK@"
BANNERS = ("org.gnome.desktop.notifications", "show-banners")
THEME = ("org.gnome.desktop.interface", "color-scheme")
TOOLS = ("wpctl", "pactl", "brightnessctl", "gsettings", "busctl", "nmcli", "gio", "loginctl",
         "systemctl", "gapplication", "wmctrl", "xdg-open", "git", "playerctl", "xdg-mime", "python3")


def default_handler(mime):
    try:
        if executable("gio"):
            line = run("gio", "mime", mime, timeout=1).splitlines()[0]
            match = re.search(r" ([a-zA-Z0-9_.+-]+)\.desktop$", line)
            if match:
                return match[1]
        if executable("xdg-mime"):
            return run("xdg-mime", "query", "default", mime, timeout=1).removesuffix(".desktop") or None
    except (IndexError, Unavailable):
        pass
    return None


@lru_cache(maxsize=1)
def capabilities():
    try:
        distro = platform.freedesktop_os_release().get("PRETTY_NAME")
    except OSError:
        distro = platform.system()
    tools = [name for name in TOOLS if executable(name)]
    audio = "PipeWire / WirePlumber" if "wpctl" in tools else "PulseAudio compatible" if "pactl" in tools else None
    brightness = "GNOME" if "gnome" in DESKTOP.lower() and "busctl" in tools else (
        "brightnessctl" if "brightnessctl" in tools and any(Path("/sys/class/backlight").glob("*")) else None)
    terminal = executable("x-terminal-emulator")
    portal = any(Path("/usr/share/xdg-desktop-portal/portals").glob("*.portal"))
    screenshot = bool(portal and Path("/usr/bin/python3").is_file() and Path("/usr/lib/python3/dist-packages/gi").is_dir())
    return dict(default_browser=default_handler("x-scheme-handler/https"),
                default_manager=default_handler("inode/directory"),
                default_terminal=Path(terminal).resolve().name if terminal else None,
                screenshot=screenshot, battery=any(Path("/sys/class/power_supply").glob("BAT*/capacity")),
                media="playerctl" if "playerctl" in tools else "MPRIS" if "busctl" in tools else None,
                distro=distro, desktop=DESKTOP, session=SESSION, tools=tools, audio=audio, brightness=brightness,
                apps=list(BINARIES), browsers=[n for n in ("Firefox","Chrome","Chromium") if n in BINARIES],
                terminals=[name for name in ("gnome-terminal", "kgx", "konsole", "xfce4-terminal", "x-terminal-emulator")
                           if executable(name)])


def get_audio():
    if executable("wpctl"):
        try:
            text = run("wpctl", "get-volume", SINK)
            percent = round(100 * float(text.split()[1]))
            if percent >= 0:
                return percent, "MUTED" in text, "wpctl"
        except (Unavailable, IndexError, ValueError, OverflowError):
            pass
    if executable("pactl"):
        match = re.search(r"(\d+)%", run("pactl", "get-sink-volume", PULSE))
        if match:
            return int(match[1]), "yes" in run("pactl", "get-sink-mute", PULSE), "pactl"
    raise Unavailable("No audio sink. Check WirePlumber or pulseaudio-utils.")


def get_light():
    if "gnome" in DESKTOP.lower() and executable("busctl"):
        try:
            value = int(run("busctl", "--user", "get-property", *POWER).split()[-1])
            if 0 <= value <= 100:
                return value, "gnome"
        except (Unavailable, IndexError, ValueError, OverflowError):
            pass
    if executable("brightnessctl"):
        current = int(run("brightnessctl", "-c", "backlight", "get"))
        maximum = int(run("brightnessctl", "-c", "backlight", "max"))
        if maximum:
            return round(current * 100 / maximum), "brightnessctl"
    raise Unavailable("No supported display control. Check GNOME Power or brightnessctl and user permissions.")


def sliders():
    result = {}
    for key, getter in (("volume", get_audio), ("brightness", get_light)):
        try:
            state = getter()
            result[key] = state[0]
            if key == "volume":
                result["muted"] = state[1]
        except (Unavailable, ValueError):
            result[key] = None
    return result


def level(action):
    volume = action.kind == "volume"
    minimum = 0 if volume else 10
    if action.value not in ("get", "up", "down", *(("mute", "unmute") if volume else ())):
        if not re.fullmatch(r"[0-9]{1,3}", action.value) or not minimum <= int(action.value) <= 100:
            raise Unavailable(f"{action.kind.capitalize()} must be between {minimum} and 100 percent.")
    return minimum


def adjust(action):
    minimum = level(action)
    audio = action.kind == "volume"
    read = get_audio if audio else get_light
    initial = read()
    current, *_, backend = initial
    value = action.value
    if value in ("mute", "unmute"):
        mute = "1" if value == "mute" else "0"
        if backend == "wpctl":
            run("wpctl", "set-mute", SINK, mute)
        else:
            run("pactl", "set-sink-mute", PULSE, mute)
    elif value != "get":
        if value in ("up", "down"):
            value = str(max(minimum, min(100, current + (5 if value == "up" else -5))))
        if backend == "wpctl":
            run("wpctl", "set-volume", SINK, value+"%", "--limit", "1.0")
        elif backend == "pactl":
            run("pactl", "set-sink-volume", PULSE, value+"%")
        elif backend == "gnome":
            run("busctl", "--user", "set-property", *POWER, "i", value)
        else:
            run("brightnessctl", "-c", "backlight", "set", value+"%")
    state = read() if value != "get" else initial
    if not audio and value != "get" and state[0] == current and int(value) != current:
        time.sleep(.12)
        state = read()
    if value in ("mute", "unmute"):
        if state[1] != (value == "mute"):
            raise Unavailable("Mute change could not be verified. Check the default audio device.")
    elif value != "get" and abs(state[0] - int(value)) > 1:
        raise Unavailable(f"Requested {value}%. Actual {action.kind} is {state[0]}%.")
    return f"{action.kind.capitalize()} is {state[0]}%" + (" (muted)." if audio and state[1] else ".")


def setting(keys, value=None):
    if "gnome" not in DESKTOP.lower():
        raise Unavailable("This setting currently requires GNOME.")
    if value is not None:
        run("gsettings", "set", *keys, value)
    actual = run("gsettings", "get", *keys).strip("'")
    if value is not None and actual != value:
        raise Unavailable("Could not verify the desktop setting.")
    return actual


def theme(action):
    setting(THEME, "prefer-dark" if action.value == "dark" else "default")
    return f"GNOME color preference set to {action.value}."


def media(action):
    if executable("playerctl"):
        try:
            run("playerctl", "status")
        except Unavailable:
            raise Unavailable("No active media player. Open a supported player first.") from None
        if action.value != "status":
            run("playerctl", action.value.lower())
        status = run("playerctl", "status")
        try:
            title = run("playerctl", "metadata", "--format", "{{title}}")[:160]
        except Unavailable:
            title = ""
        return f"Player: {status}" + (f" · {title}" if title else "")
    names = run("busctl", "--user", "--no-legend", "--no-pager", "list")
    services = [line.split()[0] for line in names.splitlines()
                if re.match(r"^org\.mpris\.MediaPlayer2\.[\w.-]+ +[0-9]", line)]
    if not services:
        raise Unavailable("No active MPRIS player. Open a supported media player first.")
    player = (services[0], "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player")
    def prop(key):
        return json.loads(run("busctl", "--user", "--json=short", "get-property", *player, key))["data"]
    if action.value != "status":
        run("busctl", "--user", "--auto-start=no", "call", *player, action.value)
    status = prop("PlaybackStatus")
    title = prop("Metadata").get("xesam:title", {}).get("data", "")
    return f"Player: {status} · {str(title)[:160]}"


def power(action):
    if os.getenv("JARVIS_SIMULATE_POWER") == "1":
        return f"Simulation only. Requested {action.value}."
    if action.value == "lock":
        run("loginctl", "lock-session")
    else:
        run("systemctl", "--no-ask-password", action.value)
    return f"Desktop accepted the {action.value} request."
