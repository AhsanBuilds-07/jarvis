# JARVIS • Phase 5

A Linux desktop assistant for Ahsan. The React dashboard combines a Three.js core, live Linux usage, browser-local tasks, push-to-talk and a local Ollama chat. FastAPI serves everything on **http://127.0.0.1:8765**. There is no paid API, remote inference provider, shell tool or permanent conversation store.

## Start an existing installation

```bash
./start.sh
# In a second terminal, when finished
./stop.sh
```

Ctrl+C also stops the foreground server. The launcher checks the virtual environment, imports, build freshness, port, health, local Ollama service and selected model. It can start an installed Ollama daemon on loopback if one is missing. It only terminates a daemon it started. Existing Ollama services are left running. A private installation under `.runtime/ollama` uses `models/ollama` for weights.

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

For manual downloads, start JARVIS or run `./scripts/ollama.sh serve` if no daemon is running. Then run the desired commands in another terminal. The wrapper invokes the installed Ollama binary with a fixed loopback address.

```bash
./scripts/ollama.sh list
./scripts/ollama.sh pull qwen3:4b
./scripts/ollama.sh pull qwen3:4b-q4_K_M
./scripts/ollama.sh pull qwen3:1.7b
./scripts/ollama.sh ps
```

**Choosing a model**

- The configured primary tag is `qwen3:4b`. Some releases, including digest 359d7dd4bcda, support thinking only. JARVIS checks Ollama's [thinking metadata](https://docs.ollama.com/capabilities/thinking). For this tag, setup also pulls the [switchable 4B quantization](https://ollama.com/library/qwen3/tags) if necessary for direct answers. Allow about 5.1 GB for the pair. The status chip and timing events identify the actual model. Enable thinking to use the original tag. It can time out on a CPU.
- Set JARVIS_AI_FAST_4B=false before setup to pin the exact 4B tag and skip the second download. A missing primary model is always reported.
- Set JARVIS_AI_MODEL=qwen3:1.7b before setup for the lightest listed option, around 1.4 GB. Small models may mix scripts, lose detail or produce incorrect code. Check important answers.
- Defaults are six CPU threads, a 4096-token window, a five-minute warm model, one generation across all tabs, thinking off where supported, and a 180-second deadline. Try the small model or 2048 tokens when memory is tight. On a 16 GB laptop, use 8192 only when necessary.

## Voice

```bash
.venv/bin/python scripts/download_models.py --whisper base --piper-voice en_US-lessac-medium
./start.sh
```

Set JARVIS_PIPER_MODEL in the ignored .env to the downloaded ONNX path. Use a modern browser with MediaRecorder, Web Audio and microphone permission on loopback. The microphone is requested only on **Push to talk**. Finish manually or pause for silence. Capture stops after 60 seconds. The 10 MiB clip is transcribed from a temporary file deleted after processing. Faster-Whisper uses local cached weights, CPU int8, VAD and language detection. A smaller tiny model is available. Download it explicitly before selecting it. Wake-word detection remains unavailable without a compatible local model.

Turn on **Speak responses** for Piper audio. The fallback allows only installed local browser voices for the detected script. English Piper cannot pronounce every Hinglish term. Devanagari needs a Hindi voice. Speech is queued in order with a 700-character budget and skips fenced code and long lines. **Stop speaking** clears playback while text can continue. Starting a recording stops playback. The entire generated response remains available on screen.

## Using the dashboard

Ask “What is my current RAM usage?”, “Add a task to learn PostgreSQL”, “Mere pending tasks batao”, “Explain Python decorators with an example” and “Ab mujhe ye Hinglish mein samjhao”. Time, date, system, help, tasks and voice controls work without Ollama. Tasks are saved only in this browser's localStorage. Mark and delete them on the task card.

Use the top-right sliders for model, language, length, temperature, context, personality, thinking and voice settings. Changes apply to later turns in this tab. Use Enter to send and Shift+Enter for a new line. Expand the conversation to read longer replies. Copy a response or code block, stop generation, or regenerate the last completed AI reply. **New chat** opens a blank expanded chat. **Clear chat** clears the current view. Both forget the socket's context. Reloading or reconnecting also starts a fresh session. No chat transcript is persisted. The system prompt lives in backend/prompts/system_prompt.txt.

The orb tracks listening, understanding, thinking, generation, playback and errors. Pointer tilt, pause, reduced motion, hidden-tab suspension and the static WebGL fallback are preserved. Microphone and Piper levels drive the audio effects. Browser speech uses word boundaries where available.

## Implementation and privacy

- app.py serves the dashboard, GET /health, /metrics, /voice/status, /ai/status and /ws. backend/session.py validates requests and separates live metrics, status, transcription, generation and cancellation. Existing voice and command events remain available.
- backend/ai/intent_router.py dispatches user text or transcripts. Local handlers read Linux counters and propose browser task changes. Only the browser confirms a successful save. Model text never enters the action path.
- backend/ai/ai_service.py streams the local /api/chat endpoint. The server ignores separate reasoning, removes common inline reasoning tags, and checks sentence and line fragments for unsupported machine claims before display or speech. Filters cannot guarantee factual accuracy. Model text is untrusted. The interface disables embedded HTML, links, images and scripts. Only local command results are authoritative.
- backend/ai/conversation.py keeps at most ten completed AI turns per socket. Estimated input tokens and Ollama generation counts reserve space for the system prompt and response. Oldest complete pairs are omitted first. The last 40 messages can appear in the UI. Cancelled turns are excluded from model memory.
- WebSocket status and generation events include ai_ready, ai_unavailable, ai_processing, ai_response_start, ai_response_chunk, ai_response_complete, ai_cancelled and ai_error. Timings measure first visible text, total generation, and audio-end to first text for voice. Tokens/s uses Ollama's evaluation count and duration. Watch CPU and RAM in the dashboard. These percentages cover the entire system.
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
npm run test:browser
TEST_PIPER=1 npm run test:browser
.venv/bin/python -u tests/live_ai.py --voice
.venv/bin/python -u tests/live_ai.py --light --voice-only
./stop.sh
```

The unit suite uses simulated Ollama and voice responses, plus real ASGI handlers and Linux metrics. Chrome tests use an isolated profile, the installed lightweight model, a simulated unsafe Markdown payload and a synthetic permission denial. Set CHROME_BIN if Chrome lives outside /usr/bin/google-chrome. TEST_PIPER feeds synthesized speech through a fake microphone and checks playback interruption. No physical recording is required. The live Python suite uses the ten real prompts, a simulated browser task list, actual streaming and optional synthetic Piper → Whisper → Ollama → Piper audio. It prints short excerpts from the fixed test prompts. The checks cover structure and keywords. Generated wording, language quality and timings vary.
