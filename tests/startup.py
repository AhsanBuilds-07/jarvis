"""Manual integration suite. Only run when this project's server is stopped."""
import http.server
import os
import subprocess
import threading
import time

import httpx


class Listener(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"status":"ok","service":"different"}')


def run(script):
    return subprocess.run([script], capture_output=True, text=True, timeout=20)


def main():
    os.environ['JARVIS_TEST_NO_CAPTURE'] = '1'
    # Binding has to succeed before we try stop.sh. No pre-existing process is touched.
    with http.server.HTTPServer(("127.0.0.1", 8765), Listener) as listener:
        thread = threading.Thread(target=listener.serve_forever, daemon=True)
        thread.start()
        try:
            start = run("./start.sh")
            assert start.returncode and "occupied" in start.stderr
            run("./stop.sh")
            assert httpx.get("http://127.0.0.1:8765/health", trust_env=False).json()["service"] == "different"
        finally:
            listener.shutdown()
            thread.join()
    server = subprocess.Popen(["./start.sh", "--eco"])
    try:
        for _ in range(80):
            try:
                health = httpx.get("http://127.0.0.1:8765/health", trust_env=False).json()
                assert health["pid"] == server.pid
                assert health["phase"] == "6.5"
                ai = httpx.get("http://127.0.0.1:8765/ai/status", trust_env=False).json()
                assert ai["model"] == "qwen3:1.7b"
                break
            except httpx.ConnectError:
                time.sleep(.25)
        else:
            raise AssertionError("JARVIS did not start")
        duplicate = run("./start.sh")
        assert duplicate.returncode == 0 and "already running" in duplicate.stdout
        assert run("./stop.sh").returncode == 0
        assert server.wait(timeout=12) == 0
        assert "already stopped" in run("./stop.sh").stdout
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=15)
    print("Unrelated port owner preserved. Start, duplicate detection and verified stop OK.")


if __name__ == "__main__":
    main()
