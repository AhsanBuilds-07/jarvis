# JARVIS • Linux desktop starter

On Linux with Python 3 and Node.js 22.12+ or 24, run the following commands from the project root.

```bash
npm ci
npm run build
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 server.py
```

Open http://127.0.0.1:8765 in a browser. Stop with Ctrl+C. The Git checkout excludes generated assets. Rebuild after editing the UI.

Try help, system, time, date, tasks, add task Learn React, or clear. Tasks are saved in localStorage for this browser and address. Use the speaker button for optional spoken replies where supported. Speech voices may use online services. No microphone or AI model is connected.

Edit main.jsx or styles.css. Use Node 22.12+ or 24, run npm ci and npm run build, then refresh the page. The FastAPI backend reads `/proc` and disk usage on Linux, serves the bundled frontend, and publishes live metrics over `/ws`. Keep it on localhost. Do not store private files in dist.

## Phase 2 • Interactive Three.js dashboard

Move the pointer over the core to tilt the light ribbons. Submit a command to pulse the sphere. The top bar controls animation and optional speech output. Rendering pauses in hidden tabs, starts paused with reduced motion, and uses a static CSS orb if WebGL 2 is unavailable. Three.js and the fonts are bundled locally.

After pulling an update, run `npm ci` and `npm run build` before starting the server. For a quick check, try the system status shortcut, create a task, refresh, toggle it and delete it. Check the pause and resume controls and try a narrow window.

## Phase 3 • FastAPI live backend

The local backend exposes `GET /health`, `GET /metrics`, and a WebSocket at `/ws`.
The dashboard subscribes to the WebSocket for live CPU, memory, and disk updates and
automatically reconnects if the server restarts. The browser's task list remains in
localStorage, while submitted commands are acknowledged by the backend as live events.
