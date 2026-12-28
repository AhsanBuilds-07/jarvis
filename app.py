"""FastAPI service for the local JARVIS dashboard."""
import asyncio
import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.ai import ollama_client
from backend.ai.ai_config import Preferences
from backend.config.settings import ROOT
from backend.session import Session
from backend.system_metrics import metrics
from backend.voice.voice_service import VoiceService

DIST = ROOT / "dist"
app = FastAPI(title="JARVIS local backend", version="5.0.0", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
voice_service = VoiceService()


@app.middleware("http")
async def local_page(request, call_next):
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
    return {"status": "ok", "service": "jarvis-backend", "phase": "5", "pid": os.getpid()}


@app.get("/metrics")
async def get_metrics():
    return await asyncio.to_thread(metrics)


@app.get("/voice/status")
async def voice_status():
    return voice_service.status()


@app.get("/ai/status")
async def ai_status():
    return await ollama_client.status(Preferences().model)


@app.websocket("/ws")
async def events(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in {"http://127.0.0.1:8765", "http://localhost:8765"}:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    try:
        await Session(websocket, voice_service).run()
    except (WebSocketDisconnect, OSError):
        pass


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
else:
    @app.get("/")
    async def missing_build() -> JSONResponse:
        return JSONResponse({"detail": "Frontend build missing. Run npm run build first."}, status_code=503)
