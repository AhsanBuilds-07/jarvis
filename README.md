# JARVIS • Phase 5

A Linux desktop assistant for Ahsan. The React dashboard combines a Three.js core, live Linux usage, browser-local tasks, push-to-talk and a local Ollama chat. FastAPI serves everything on **http://127.0.0.1:8765**. There is no paid API, remote inference provider, shell tool or permanent conversation store.

## Start an existing installation

```bash
./start.sh
# Or start in Eco Mode
./start.sh --eco
# In a second terminal, when finished
./stop.sh
```

Ctrl+C also stops the foreground server. The launcher checks the virtual environment, imports, build freshness, port, health, local Ollama service and selected model. It can start an installed Ollama daemon on loopback if one is missing. It only terminates a daemon it started. No model loads until you ask an AI question. Existing Ollama services are left running. A private installation under `.runtime/ollama` uses `models/ollama` for weights.

A busy port never triggers a kill. Stop checks the project lock, Linux PID file descriptor, process owner, script path, working directory and health PID. If verification fails, inspect the original terminal. An unrelated port owner must be managed separately.

## Fresh setup

Use Linux, Python 3.11 or 3.12, and Node.js 20.19+ on the 20.x line, 22.12+ or 24. Run from the repository root.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci
npm run build
test -f .env || cp .env.example .env
```

Install [Ollama for Linux](https://docs.ollama.com/linux) if needed. A system install and a private install are alternatives. For a private CPU install on Linux x86-64, with curl, tar and zstd available, use the following in a fresh checkout.

```bash
mkdir -p .runtime/ollama
curl -fLsS https://ollama.com/download/ollama-linux-amd64.tar.zst \
  | tar --zstd -xf - -C .runtime/ollama --exclude='*cuda*' --exclude='*vulkan*' --exclude='*rocm*'
.venv/bin/python scripts/setup_ai.py
```

The setup script runs the official Ollama CLI for the model selected in `.env`. It needs network access once. Normal startup does not pull models. If using a system installation, run the same setup script with the system service running. Keep the service on 127.0.0.1:11434. Set OLLAMA_NO_CLOUD=1, OLLAMA_MAX_LOADED_MODELS=1 and OLLAMA_NUM_PARALLEL=1 in the service environment. The bundled launcher sets these for a daemon it starts.

To download manually, start JARVIS or run `./scripts/ollama.sh serve` if no daemon is running. Run **one** pull command in a second terminal. The wrapper uses a fixed loopback address.

```bash
./scripts/ollama.sh list
./scripts/ollama.sh pull qwen3:1.7b
# Optional alternative
./scripts/ollama.sh pull qwen3:4b
./scripts/ollama.sh ps
```

### Models and memory

Fresh installs use `qwen3:1.7b` with 2048 context tokens. Existing `.env` files take precedence over the defaults. To try the new defaults without editing your file, use `JARVIS_AI_MODEL=qwen3:1.7b JARVIS_AI_CONTEXT=2048 ./start.sh`. Settings in the dashboard last for the current tab.

| Setting | Default | Behavior |
| --- | --- | --- |
| JARVIS_AI_MODEL | qwen3:1.7b | Local tag, verified against Ollama tags and metadata before use |
| JARVIS_AI_CONTEXT | 2048 | 2048, 4096 or 8192 tokens. Larger windows use more memory |
| JARVIS_AI_KEEP_ALIVE | 120 | Idle seconds, 0 to 900. Zero unloads after each response |
| JARVIS_AI_THREADS | 6 | 1 to 8 CPU threads. Eco caps this at 4 |
| JARVIS_AI_TIMEOUT | 180 | Total generation deadline in seconds, 10 to 300 |
| JARVIS_AI_MAX_TOKENS | 512 | Auto budget, 128 to 2048. Brief caps at 256 and Detailed requests up to 2048 |
| JARVIS_AI_THINKING | false | Off where the model supports direct answers. Thinking may require more output tokens |
| JARVIS_AI_TEMPERATURE | 0.6 | 0 to 1 |
| JARVIS_ECO | false | Same starting profile as the Eco switch when true |
| JARVIS_WHISPER_IDLE | 90 | Voice worker idle seconds, 1 to 900. Startup in Eco defaults to 25 |

- Some `qwen3:4b` releases require thinking. Setup pulls only your chosen tag. For direct replies, explicitly install `./scripts/ollama.sh pull qwen3:4b-q4_K_M` and select it. When both are installed the existing automatic switch uses that local quantization for direct answers. Set `JARVIS_AI_FAST_4B=false` to pin the exact tag. The interface shows the model actually used.
- Choose **Assistant settings → Animation quality**. Balanced targets 30 FPS. Eco targets 15 FPS, uses fewer particles, selects 1.7B with 2048 tokens, disables thinking and unloads after each request unless you uncheck immediate unload. High targets up to 60 FPS. Switching out of Eco restores your preferences. During inference the core uses the Eco profile. When Chrome reports software rendering, JARVIS caps frame rates at 12 FPS or 6 in Eco to leave CPU time for other apps.
- The dashboard shows available RAM and warns below 1536 MiB. **Unload model** checks the selected model in Ollama first. It refuses during JARVIS generation. If using a shared Ollama service, unloading that tag can affect its warm cache in other apps. JARVIS never stops shared services. No automatic swapping or system-level tuning is applied.
- Status reads check tags, capabilities and resident models on demand, after generation, around expiry and every two minutes in a visible tab. Use **Refresh models** for changes made elsewhere. Linux readings share a short cache and refresh every 4 seconds, every 10 in Eco or every 45 in a hidden tab.

## Voice

```bash
.venv/bin/python scripts/download_models.py --whisper base --piper-voice en_US-lessac-medium
./start.sh
```

Set JARVIS_PIPER_MODEL in the ignored .env to the downloaded ONNX path. Use a modern browser with MediaRecorder, Web Audio and microphone permission on loopback. The microphone is requested only on **Push to talk**. Finish manually or pause for silence. Capture stops after 60 seconds. The 10 MiB clip is transcribed from a temporary file deleted after processing. Faster-Whisper uses local cached weights, CPU int8, VAD and language detection. A smaller tiny model is available. Download it explicitly before selecting it. Wake-word detection remains unavailable without a compatible local model.

One serial voice worker loads Whisper and Piper lazily, reuses them across turns and exits after inactivity. A small Python multiprocessing tracker may remain until shutdown. Turn on **Speak responses** for Piper audio. The fallback allows only installed local browser voices for the detected script. English Piper cannot pronounce every Hinglish term. Devanagari needs a Hindi voice. Speech is queued in order with a 700-character budget and skips fenced code and long lines. **Stop speaking** clears playback while text can continue. Starting a recording stops playback. The entire generated response remains available on screen.

## Using the dashboard

Ask “What is my current RAM usage?”, “Add a task to learn PostgreSQL”, “Mere pending tasks batao”, “Explain Python decorators with an example” and “Ab mujhe ye Hinglish mein samjhao”. Time, date, system, help, tasks and voice controls work without Ollama. Tasks are saved only in this browser's localStorage. Mark and delete them on the task card.

Use the top-right sliders for model, language, length, temperature, context, personality, thinking and voice settings. Changes apply to later turns in this tab. Use Enter to send and Shift+Enter for a new line. Expand the conversation to read longer replies. Copy a response or code block, stop generation, or regenerate the last completed AI reply. **New chat** opens a blank expanded chat. **Clear chat** clears the current view. Both forget the socket's context. Reloading or reconnecting also starts a fresh session. No chat transcript is persisted. The system prompt lives in backend/prompts/system_prompt.txt.

The orb tracks listening, understanding, thinking, generation, playback and errors. Pointer tilt, pause, reduced motion, hidden-tab suspension and the static WebGL fallback are preserved. Microphone and Piper levels drive the audio effects. Browser speech uses word boundaries where available.

## Implementation and privacy

- app.py serves the dashboard, GET /health, /metrics, /voice/status, /ai/status and /ws. backend/session.py validates requests and separates live metrics, status, transcription, generation and cancellation. WebSocket clients must send an Origin matching the loopback Host on port 8765. Use increasing positive request IDs per connection. The dashboard ignores stale responses. Existing voice and command events remain available.
- backend/ai/intent_router.py dispatches user text or transcripts. Local handlers read Linux counters and propose browser task changes. Only the browser confirms a successful save. Model text never enters the action path.
- backend/ai/ai_service.py streams the local /api/chat endpoint. One HTTPX pool serves all tabs, and a single generation lock protects inference and unloading. The server ignores separate reasoning, removes common inline reasoning tags, and checks sentence and line fragments for unsupported machine claims before display or speech. Filters cannot guarantee factual accuracy. Model text is untrusted. The interface disables embedded HTML, links, images and scripts. Only local command results are authoritative.
- backend/ai/conversation.py keeps at most ten completed AI turns per socket. Estimated input tokens and Ollama generation counts reserve space for the system prompt and response. Oldest complete pairs are omitted first. The last 40 messages can appear in the UI. Cancelled turns are excluded from model memory.
- Prompt language cues are counted in the input budget. Small models can switch languages, lose details, or produce incorrect examples. Check important answers and generated code.
- WebSocket status and generation events include ai_ready, ai_unavailable, ai_processing, ai_response_start, ai_response_chunk, ai_response_complete, ai_cancelled, ai_error and ai_unload_result. Timings measure first visible text, total generation, and audio-end to first text for voice. Tokens/s uses Ollama's evaluation count and duration. Watch CPU and RAM in the dashboard. These percentages cover the entire system.
- Private files, models, runtime, recordings, credentials and builds stay outside Git. Avoid putting private data in dist or public. No desktop automation or long-term memory is included.

## Repeatable checks

```bash
npm run build
.venv/bin/python -m unittest discover -s tests -v
# Start with the project stopped. This test needs a free port 8765.
.venv/bin/python tests/startup.py
./start.sh
```

In another terminal, run the following sequentially to avoid competing for the model.

```bash
.venv/bin/python tests/resources.py
npm run test:browser
npm run test:render
TEST_ECO=1 npm run test:render
TEST_PAUSED=1 npm run test:render
TEST_PIPER=1 npm run test:browser
.venv/bin/python -u tests/live_ai.py --light --voice
# Use an otherwise idle Ollama service. This test unloads qwen3:1.7b.
.venv/bin/python tests/residency.py
./stop.sh
```

The unit suite uses simulated Ollama and voice responses, plus real ASGI handlers and Linux metrics. Chrome tests use an isolated profile, the installed lightweight model, a simulated unsafe Markdown payload and a synthetic permission denial. Set CHROME_BIN if Chrome lives outside /usr/bin/google-chrome. TEST_PIPER feeds synthesized speech through a fake microphone and checks playback interruption. No physical recording is required. The live Python suite uses the ten example prompts plus a Hindi prompt, a simulated browser task list, actual streaming and optional synthetic Piper → Whisper → Ollama → Piper audio. It prints short excerpts from the fixed test prompts. The checks cover structure and keywords. Generated wording, language quality and timings vary.

For a voice memory check, start with `JARVIS_WHISPER_IDLE=5 ./start.sh` and run `.venv/bin/python tests/resources.py --voice-cycle` in a separate terminal. The test synthesizes a time question and checks worker exit. The Linux benchmark samples process RSS and CPU over eight seconds with one WebSocket connected. The renderer test measures an isolated headless Chrome session, which may use software rendering.

### Manual voice check

1. Enable **Speak responses** and use **Push to talk**. Grant microphone permission only when ready.
2. Ask “What time is it?” and check the transcript and spoken answer. Listen for echo.
3. Ask for a Python example. Confirm the explanation is spoken and code stays on screen.
4. Use **Stop speaking** while text streams, then **Stop generating**. Check that the microphone indicator turns off after capture.
