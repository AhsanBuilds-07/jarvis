"""FastAPI service for the local JARVIS dashboard."""

import asyncio
import base64
import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from backend.system_metrics import metrics

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
app = FastAPI(title="JARVIS local backend", version="3.0.0")


from backend.voice.audio_manager import AudioManager
from backend.voice.speech_to_text import VoiceDependencyError
from backend.voice.voice_service import VoiceService

voice_service = VoiceService()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "jarvis-backend", "phase": "4"}


@app.get("/metrics")
async def get_metrics() -> dict[str, int]:
    return metrics()


@app.get("/voice/status")
async def voice_status() -> dict:
    return voice_service.status()


@app.websocket("/ws")
async def events(websocket: WebSocket) -> None:
    await websocket.accept()
    audio = AudioManager()
    tasks: list[dict] = []
    voice_options = {"rate": 1.0, "volume": 1.0}
    try:
        await websocket.send_json({"type": "connected", "message": "Live link online"})
        await websocket.send_json({"type": "voice_status", "data": voice_service.status()})
        while True:
            try:
                message = await asyncio.wait_for(websocket.receive(), timeout=4)
                if message.get("bytes") is not None:
                    try:
                        audio.append(message["bytes"])
                    except ValueError as exc:
                        await websocket.send_json({"type": "voice_error", "message": str(exc)})
                        audio.reset()
                    continue
                message = message.get("text", "")
                try:
                    payload = json.loads(message)
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "voice_error", "message": "Invalid message format."})
                    continue
                event_type = payload.get("type")
                if event_type == "command":
                    command = str(payload.get("command", ""))[:180]
                    result = voice_service.commands.handle(command, payload.get("tasks", []))
                    await websocket.send_json({"type": "command_ack", "command": command})
                    await websocket.send_json({
                        "type": "response",
                        "text": result.response,
                        "action": result.action,
                        "task": result.task,
                    })
                elif event_type == "audio_start":
                    audio.reset()
                    tasks = payload.get("tasks", []) if isinstance(payload.get("tasks", []), list) else []
                    options = payload.get("voice_options", {})
                    if isinstance(options, dict):
                        voice_options = options
                    await websocket.send_json({"type": "listening_started"})
                elif event_type == "audio_end":
                    await websocket.send_json({"type": "listening_stopped"})
                    await websocket.send_json({"type": "processing"})
                    try:
                        result = await voice_service.transcribe(audio, tasks)
                        await websocket.send_json({"type": "transcription", **result})
                        await websocket.send_json({
                            "type": "response",
                            "text": result["response"],
                            "action": result.get("action"),
                            "task": result.get("task"),
                        })
                        if voice_service.tts.available:
                            audio_data = await asyncio.to_thread(
                                voice_service.tts.synthesize,
                                result["response"],
                                float(voice_options.get("rate", 1.0)),
                                float(voice_options.get("volume", 1.0)),
                            )
                            if audio_data:
                                await websocket.send_json({"type": "speaking_started"})
                                await websocket.send_json({
                                    "type": "speech_audio",
                                    "data": base64.b64encode(audio_data).decode("ascii"),
                                    "mime": "audio/wav",
                                })
                    except (VoiceDependencyError, ValueError, OSError) as exc:
                        await websocket.send_json({"type": "voice_error", "message": str(exc)})
                elif event_type == "speaking_stopped":
                    await websocket.send_json({"type": "speaking_stopped"})
                elif event_type == "wake_word_status":
                    await websocket.send_json({"type": "voice_status", "data": voice_service.status()})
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
