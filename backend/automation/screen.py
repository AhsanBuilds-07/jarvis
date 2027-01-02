"""A single user-initiated screenshot portal, with no desktop polling."""
import asyncio
from datetime import datetime
from pathlib import Path

from .common import Unavailable, open_default
from .files import checked, fingerprint, parent


def directory():
    return checked(checked(Path.home() / "Pictures") / "JARVIS")


def latest(_):
    path = max(directory().glob("JARVIS-*.png"), default=None)
    if not path or not fingerprint(path):
        raise Unavailable("No saved JARVIS screenshot.")
    open_default(path)
    return "Requested the latest JARVIS screenshot."


async def screenshot(_):
    folder = directory()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = folder / datetime.now().strftime("JARVIS-%Y-%m-%d-%H%M%S-%f.png")
    # Pass a pinned directory to the isolated system interpreter for PyGObject.
    with parent(dest) as fd:
        child = await asyncio.create_subprocess_exec(
            "/usr/bin/python3", "-I", str(Path(__file__).with_name("portal.py")),
            f"/proc/self/fd/{fd}/{dest.name}", pass_fds=(fd,),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with asyncio.timeout(70):
                code = await child.wait()
        except TimeoutError:
            raise Unavailable("Screenshot request expired.") from None
        finally:
            if child.returncode is None:
                try:
                    child.terminate()
                    await asyncio.wait_for(child.wait(), 3)
                except TimeoutError:
                    child.kill()
                    await child.wait()
                except ProcessLookupError:
                    pass
    if code or not fingerprint(dest) or not dest.stat().st_size:
        raise Unavailable("Capture cancelled or unavailable. Check the desktop portal and python3-gi.")
    return f"Saved {dest}."
