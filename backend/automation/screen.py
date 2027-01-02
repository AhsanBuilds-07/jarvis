from datetime import datetime
from pathlib import Path

from .common import Unavailable, open_default, run


def screenshot(action):
    folder = Path.home() / "Pictures" / "JARVIS"
    if folder.resolve() != folder:
        raise Unavailable("Choose a local Pictures directory without symbolic links.")
    if action.kind == "latest":
        path = max(folder.glob("JARVIS-*.png"), default=None)
        if not path or not path.is_file() or path.is_symlink():
            raise Unavailable("No saved JARVIS screenshot.")
        open_default(path)
        return "Requested the latest JARVIS screenshot."
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = folder / datetime.now().strftime("JARVIS-%Y-%m-%d-%H%M%S-%f.png")
    try:
        run("python3", "-I", str(Path(__file__).with_name("portal.py")), str(dest), timeout=70)
    except Unavailable:
        raise Unavailable("Capture cancelled or unavailable. Check the desktop portal and python3-gi.") from None
    if not dest.is_file() or not dest.stat().st_size:
        raise Unavailable("No screenshot was saved.")
    return f"Saved {dest}."
