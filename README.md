# JARVIS • Linux desktop starter

On Linux with Python 3 and Node.js 22.12+ or 24, run the following commands from the project root.

```bash
npm ci
npm run build
python3 server.py
```

Open http://127.0.0.1:8765 in a browser. Stop with Ctrl+C. The Git checkout excludes generated assets. Rebuild after editing the UI.

Try help, system, time, date, tasks, add task Learn React, or clear. Tasks are saved in localStorage for this browser and address. Use the speaker button for optional spoken replies where supported. Speech voices may use online services. No microphone or AI model is connected.

Edit main.jsx or styles.css. Use Node 22.12+ or 24, run npm ci and npm run build, then refresh the page. The Python standard library server reads /proc and disk usage on Linux. Keep it on localhost. Do not store private files in dist.
