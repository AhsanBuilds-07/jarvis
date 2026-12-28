# JARVIS • Linux desktop starter

On Linux with Python 3 and Node.js 22.12+ or 24, run the following commands from the project root.

```bash
npm ci
npm run build
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
./start.sh
```

Open http://127.0.0.1:8765 in a browser. Stop with Ctrl+C. The Git checkout excludes generated assets. Rebuild after editing the UI.

Try help, system, time, date, tasks, add task Learn React, or clear. Tasks are saved in localStorage for this browser and address. Use the microphone button for explicit push-to-talk. The backend never starts microphone capture by itself.

Edit main.jsx or styles.css. Use Node 22.12+ or 24, run npm ci and npm run build, then refresh the page. The FastAPI backend reads `/proc` and disk usage on Linux, serves the bundled frontend, and publishes live metrics over `/ws`. Keep it on localhost. Do not store private files in dist.

## Phase 2 • Interactive Three.js dashboard

Move the pointer over the core to tilt the light ribbons. Submit a command to pulse the sphere. The top bar controls animation and optional speech output. Rendering pauses in hidden tabs, starts paused with reduced motion, and uses a static CSS orb if WebGL 2 is unavailable. Three.js and the fonts are bundled locally.

After pulling an update, run `npm ci` and `npm run build` before starting the server. For a quick check, try the system status shortcut, create a task, refresh, toggle it and delete it. Check the pause and resume controls and try a narrow window.

## Phase 3 • FastAPI live backend

The local backend exposes `GET /health`, `GET /metrics`, and a WebSocket at `/ws`.
The dashboard subscribes to the WebSocket for live CPU, memory, and disk updates and
automatically reconnects if the server restarts. The browser's task list remains in
localStorage, while submitted commands are acknowledged by the backend as live events.

## Phase 4 • Offline voice interaction

Phase 4 adds a permission-based browser microphone flow and a CPU-first local voice
pipeline:

- Faster-Whisper `base` is loaded once, uses CPU `int8`, multilingual detection, and
  built-in VAD. Change `JARVIS_WHISPER_MODEL` to `small` if the laptop can afford the
  extra RAM; `tiny` is a lower-resource alternative.
- Piper is used when `JARVIS_PIPER_MODEL` points to a downloaded `.onnx` voice. The
  browser's Speech Synthesis API remains the fallback. Only one response is spoken at
  a time and Stop speaking interrupts it.
- “Hey Jarvis” continuous wake word is disabled by default. The current Python 3.12
  Linux environment has no compatible `tflite-runtime` wheel and no compatible
  pretrained Hey Jarvis model is configured, so the UI honestly reports it unavailable.
  Push-to-talk is the reliable fallback.

Prepare models once (network is only needed for this setup):

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python scripts/download_models.py --whisper base --piper-voice en_US-lessac-medium
cp .env.example .env
```

Then set `JARVIS_PIPER_MODEL` in `.env` to the downloaded Piper `.onnx` file and run:

```bash
./start.sh
```

For Hindi/Hinglish, Faster-Whisper automatically detects supported spoken language.
Piper voice availability depends on the downloaded voice; if a Hindi voice is not
available locally, the browser fallback is used. Browser microphone permission must
be granted on `http://127.0.0.1:8765`.

Voice events use the existing WebSocket: `listening_started`, `processing`,
`transcription`, `response`, `speech_audio`, `speaking_stopped`, and `voice_error`.
Audio clips are held in memory, bounded to 10 MB, sent only to the loopback backend,
written to a temporary file for transcription, and deleted immediately afterward.

Basic supported voice commands include:

- “What time is it?”, “Jarvis kitna time hua hai?”, “Aaj ki date kya hai?”
- “What is my CPU usage?”, “RAM kitni use ho rahi hai?”, “How much storage is used?”
- “Show my tasks”, “Mere pending tasks batao”, “Ek task add karo Revise Python”
- “Stop speaking”, “Jarvis chup ho jao”, and “Help”

Run the automated checks with:

```bash
.venv/bin/python -m unittest discover -s tests
```

Linux audio packages are not required for browser capture. A modern browser with
`getUserMedia`, `MediaRecorder`, and Web Audio support is required. No microphone
recordings, models, or generated build files are committed; `models/`, `test_audio/`,
and audio files are ignored by Git.
