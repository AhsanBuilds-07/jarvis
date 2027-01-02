"""FastAPI service for the local JARVIS dashboard."""
import asyncio
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.ai import ollama_client
from backend.ai.ai_config import Preferences, effective
from backend.config.settings import ROOT, settings
from backend.session import Session
from backend.automation.permissions import same_user
from backend.system_metrics import metrics
from backend.voice.voice_service import VoiceService
from backend.voice.handsfree import HandsFree

DIST = ROOT / "dist"
LOCAL_HOSTS = {"127.0.0.1:8765", "localhost:8765"}
voice_service = VoiceService()
handsfree = HandsFree(voice_service)
connections = asyncio.Semaphore(8)


@asynccontextmanager
async def lifespan(app):
    async with ollama_client.pool():
        try:
            await handsfree.startup()
            yield
        finally:
            await handsfree.disable(forget=False)
            voice_service.release()


app = FastAPI(title="JARVIS local backend", version="6.5.0", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def local_page(request, call_next):
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    if origin and (host not in LOCAL_HOSTS or origin != f"http://{host}"):
        return JSONResponse({"detail": "Local requests only."}, status_code=403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; connect-src 'self' ws://127.0.0.1:8765 ws://localhost:8765; "
        "style-src 'self' 'unsafe-inline'; media-src 'self' data:; object-src 'none'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/health")
async def health():
    return {"status": "ok", "service": "jarvis-backend", "phase": "6.5", "pid": os.getpid()}


@app.get("/metrics")
async def get_metrics():
    return await asyncio.to_thread(metrics)


@app.get("/voice/status")
async def voice_status():
    return voice_service.status()


@app.get("/ai/status")
async def ai_status():
    return await ollama_client.status(effective(Preferences(), settings.eco).model)


@app.websocket("/ws")
async def events(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if (host not in LOCAL_HOSTS or origin != f"http://{host}"
            or len(websocket.headers.getlist("origin")) != 1 or len(websocket.headers.getlist("host")) != 1
            or connections.locked()):
        await websocket.close(code=1008)
        return
    async with connections:
        if not await asyncio.to_thread(same_user, websocket.client):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            await Session(websocket, voice_service, handsfree).run()
        except (WebSocketDisconnect, OSError):
            pass


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
else:
    @app.get("/")
    async def missing_build() -> JSONResponse:
        return JSONResponse({"detail": "Frontend build missing. Run npm run build first."}, status_code=503)
