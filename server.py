"""Linux loopback launcher. Keep the lock for the lifetime of this server."""
import asyncio
import fcntl
import http.client
import json
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / ".runtime"
LOCK = RUNTIME / "server.lock"
URL = "http://127.0.0.1:8765"


def health():
    connection = http.client.HTTPConnection("127.0.0.1", 8765, timeout=1)
    try:
        connection.request("GET", "/health")
        with connection.getresponse() as response:
            if response.status != 200:
                return {}
            info = json.loads(response.read(2048))
        if info.get("service") == "jarvis-backend" and info.get("status") == "ok":
            return info
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    return {}


def occupied():
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", 8765))
            return False
        except OSError:
            return True


def stop():
    if not LOCK.is_file():
        print("No server started by this checkout.")
        return
    with LOCK.open() as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            print("JARVIS is already stopped.")
            return
        except BlockingIOError:
            pass
        # A pidfd cannot target a different process if a PID is recycled.
        pid = int(lock.read())
        fd = os.pidfd_open(pid)
        try:
            proc = Path("/proc") / str(pid)
            argv = (proc / "cmdline").read_bytes().split(b"\0")
            if (proc.stat().st_uid != os.getuid() or len(argv) < 2 or
                    (ROOT / os.fsdecode(argv[1])).resolve() != ROOT / "server.py" or
                    (proc / "cwd").resolve() != ROOT or health().get("pid") != pid):
                sys.exit("Could not verify this project's running JARVIS. Nothing stopped.")
            signal.pidfd_send_signal(fd, signal.SIGTERM)
            poll = select.poll()
            poll.register(fd, select.POLLIN)
            if not poll.poll(15000):
                sys.exit("Shutdown is still pending. No further signal sent.")
            print("JARVIS stopped.")
        finally:
            os.close(fd)


def prepare():
    from importlib.metadata import version
    from importlib.util import find_spec

    import uvicorn
    import backend.session
    import websockets
    import dotenv
    from backend.ai.ai_config import Preferences, VoiceOptions

    from backend.automation.controls import capabilities
    from backend.config.settings import settings
    caps = capabilities()
    print(f"{caps['distro']} · {caps['desktop']} / {caps['session']} · {len(caps['apps'])} apps · {caps['audio'] or 'no audio utility'} · {'Eco' if settings.eco else 'Balanced'}")
    print(f"Defaults · {caps['default_browser'] or 'browser unknown'} / "
          f"{caps['default_manager'] or 'file manager unknown'} / {caps['default_terminal'] or 'terminal unknown'}")
    print(f"Brightness: {caps['brightness'] or 'unavailable'} · media: {caps['media'] or 'unavailable'} · "
          f"screenshot: {'portal detected' if caps['screenshot'] else 'check portal and python3-gi'}")
    consent = (RUNTIME / "hands-free.json").is_file() and os.getenv("JARVIS_TEST_NO_CAPTURE") != "1"
    print("Hands-free · " + ("restoring approved input after lock check" if consent else "off · choose Voice to opt in"))
    Preferences()
    VoiceOptions()
    for package in ("faster_whisper", "piper", "av"):
        if find_spec(package) is None:
            print(f"Optional voice dependency missing: {package}. Install requirements.txt.")
    print(f"Python backend ready (FastAPI {version('fastapi')}, Uvicorn {uvicorn.__version__}).", flush=True)


def frontend():
    dist = ROOT / "dist"
    index = dist / "index.html"
    sources = [*ROOT.glob("*.jsx"), *ROOT.glob("*.js"), *ROOT.glob("*.css"), *ROOT.glob("public/*"),
               ROOT / "index.html", ROOT / "package.json", ROOT / "package-lock.json"]
    if index.is_file() and index.stat().st_mtime >= max(p.stat().st_mtime for p in sources):
        import re
        assets = re.findall(r'(?:href|src)="/(assets/[^"]+)"', index.read_text())
        chunks = ("three*.js", "Chat*.js", "*.woff2")
        if (assets and all((dist / path).is_file() for path in assets)
                and all(any((dist / "assets").glob(pattern)) for pattern in chunks)
                and (dist / "jarvis.svg").is_file()):
            return
    if not (ROOT / "node_modules/.bin/vite").is_file():
        sys.exit("Missing frontend dependencies. Run npm ci first.")
    print("Building the dashboard…", flush=True)
    try:
        subprocess.run(["npm", "run", "build"], check=True)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("Build failed. Check Node.js and run npm ci && npm run build.")


async def check_model():
    from backend.ai import ollama_client
    from backend.ai.ai_config import Preferences, effective
    from backend.config.settings import settings
    options = effective(Preferences(), settings.eco)
    model = options.model
    state = await ollama_client.status(model)
    child = None
    if not state["running"] and state["installed"]:
        print("Starting Ollama on loopback…", flush=True)
        child = subprocess.Popen([ROOT / "scripts/ollama.sh", "serve"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        for _ in range(30):
            await asyncio.sleep(.2)
            state = await ollama_client.status(model)
            if state["running"] or child.poll() is not None:
                break
    active = state.get("direct_model", model) if not options.thinking else model
    mode = "Eco" if settings.eco else "Balanced"
    print(f"{mode} • {active} • {state['message']} • {options.context} tokens • idle {options.keep_alive}s", flush=True)
    if not state["ready"]:
        print("Local commands and the dashboard remain available.", flush=True)
    return child


def start():
    if sys.argv[1:] == ["--eco"]:
        os.environ["JARVIS_ECO"] = "1"
    elif sys.argv[1:]:
        sys.exit("Usage: ./start.sh [--eco]")
    RUNTIME.mkdir(exist_ok=True)
    with LOCK.open("a+") as lock:
        if occupied():
            if health():
                print("JARVIS is already running at", URL)
                return
            sys.exit("Port 8765 is occupied by another service. Nothing stopped.")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("This checkout is already starting JARVIS.")
        lock.seek(0)
        lock.truncate()
        lock.write(str(os.getpid()))
        lock.flush()
        try:
            prepare()
        except (ImportError, ValueError):
            sys.exit("Check .env settings and run .venv/bin/python -m pip install -r requirements.txt.")
        frontend()
        import uvicorn
        # Uvicorn re-raises SIGTERM after shutdown. Unwind the finally block
        # so our private Ollama child cannot outlive the process lock.
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        child = asyncio.run(check_model())
        try:
            print("Open", URL, " • Ctrl+C or ./stop.sh to stop", flush=True)
            uvicorn.run("app:app", host="127.0.0.1", port=8765, access_log=False,
                        proxy_headers=False, ws_max_size=10*1024*1024, ws_max_queue=4)
        finally:
            if child and child.poll() is None:
                child.terminate()
                child.wait(timeout=10)


if __name__ == "__main__":
    os.chdir(ROOT)
    try:
        stop() if sys.argv[1:] == ["--stop"] else start()
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Cannot manage JARVIS safely ({type(exc).__name__}). Check the local installation.")
