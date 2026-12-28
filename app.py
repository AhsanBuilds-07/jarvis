"""FastAPI service for the local JARVIS dashboard."""

import asyncio
import json
import shutil
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
app = FastAPI(title="JARVIS local backend", version="3.0.0")


def _cpu_sample() -> tuple[int, int]:
    values = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(values), sum(values[3:5])


def metrics() -> dict[str, int]:
    """Return a lightweight snapshot of Linux CPU, memory and disk usage."""
    total_before, idle_before = _cpu_sample()
    time.sleep(0.08)
    total_after, idle_after = _cpu_sample()
    memory = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
    disk = shutil.disk_usage("/")
    return {
        "cpu": round(100 * (1 - (idle_after - idle_before) / max(1, total_after - total_before))),
        "ram": round(100 * (1 - memory["MemAvailable"] / max(1, memory["MemTotal"]))),
        "disk": round(100 * disk.used / max(1, disk.total)),
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "jarvis-backend", "phase": "3"}


@app.get("/metrics")
async def get_metrics() -> dict[str, int]:
    return metrics()


@app.websocket("/ws")
async def events(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        await websocket.send_json({"type": "connected", "message": "Live link online"})
        while True:
            try:
                message = await asyncio.wait_for(websocket.receive_text(), timeout=4)
                payload = json.loads(message)
                if payload.get("type") == "command":
                    await websocket.send_json({"type": "command_ack", "command": str(payload.get("command", ""))[:180]})
            except asyncio.TimeoutError:
                pass
            await websocket.send_json({"type": "metrics", "data": metrics()})
    except WebSocketDisconnect:
        return


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
else:
    @app.get("/")
    async def missing_build() -> JSONResponse:
        return JSONResponse({"detail": "Frontend build missing. Run npm run build first."}, status_code=503)
