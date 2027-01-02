# JARVIS • Phase 6.5

A Linux desktop assistant for Ahsan. The React dashboard combines a Three.js core, live Linux usage, browser-local tasks, opt-in background voice, push-to-talk, a local Ollama chat and approved Linux laptop controls. FastAPI serves everything on **http://127.0.0.1:8765**. There is no paid API, remote inference provider, shell tool or permanent conversation store.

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

Basic commands and automation work without Ollama or speech models. For local AI, install [Ollama for Linux](https://docs.ollama.com/linux) if needed. A system install and a private install are alternatives. For a private CPU install on Linux x86-64, with curl, tar and zstd available, use the following in a fresh checkout.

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
- Status reads check tags, capabilities and resident models on demand, after generation, around expiry and every two minutes in a visible tab. Use **Refresh models** for changes made elsewhere. Linux readings share a short cache and refresh every 4 seconds, every 10 in Eco, Study or Focus or every 45 in a hidden tab.

## Hands-free voice

### One-time setup

After the Python and Node installation above, run the following from the checkout in your logged-in desktop session.

```bash
.venv/bin/python -m pip install -r requirements.txt
./setup_voice.sh
./setup_voice.sh --check
./start.sh --eco
```

Setup checks the virtual environment and fetches missing model files into ignored `models/`. It leaves `.env` intact. The offline check verifies the complete ONNX wake pipeline, Silero, multilingual Whisper, both Piper voices, native tools, GTK, the desktop lock API and device names. Neither operation opens a microphone. CPU ONNX Runtime runs the official openWakeWord **Hey Jarvis v0.1** model, embedding network and mel spectrogram directly. No TFLite runtime is required. Downloads use official sources with pinned SHA-256 digests for wake and Piper assets. Review [openWakeWord terms](https://github.com/dscripka/openWakeWord#license), the [Hindi Pratham card](https://huggingface.co/rhasspy/piper-voices/blob/main/hi/hi_IN/pratham/medium/MODEL_CARD), [English Lessac card](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/lessac/medium/MODEL_CARD) and [licenses](LICENSES.txt). The wake models and Hindi training data have noncommercial share-alike terms.

The tested environment is Ubuntu GNOME Wayland, Python 3.12 and PipeWire with PulseAudio compatibility. The Ubuntu packages for missing tools are `pulseaudio-utils` (parec, pacat, pactl), `python3-gi`, `gir1.2-gtk-3.0` and `systemd` (busctl). A GNOME or freedesktop ScreenSaver session bus service is required. Keep your existing audio stack. The browser uses its own permission for manual push-to-talk.

1. Open **http://127.0.0.1:8765**. Select **Voice** or type “Enable hands-free mode”. Select the system default or one connected input. Output monitors are excluded.
2. Select **Enable hands-free mode**, read the disclosure, then **Allow background microphone** within 35 seconds. This opts in for future JARVIS launches. The ignored `.runtime/hands-free.json` stores consent and input selection. An old `JARVIS_WAKE_WORD` flag cannot grant access.
3. Wait for **Mic on · Standby** in the desktop window. Say **Hey Jarvis**, wait for the short acknowledgement and speak. Or say **Hey Jarvis, what time is it?** in one sentence. Speak again within 12 seconds of a reply. Only the complete wake phrase is supported in standby. “Jarvis” alone can prefix a follow-up.
4. **Stop** interrupts a turn. **Mic off** or **Disable hands-free mode** revokes permission. Closing the native microphone window also revokes it. Say “Disable hands-free mode” during an awake turn to turn it off. “Thank you Jarvis”, “Bas Jarvis”, “That's all” and “Go to sleep” return to wake-word standby with the microphone still active.
5. Closing the browser leaves the server and native assistant running. **./stop.sh** stops the verified server, indicator, capture and playback. Explicit permission survives an ordinary stop. To revoke it with the server stopped, remove just the consent file above. Refresh an existing dashboard after a server upgrade.

Login startup is optional and separate. Run `.venv/bin/python scripts/voice_autostart.py enable` only if you want an XDG user login entry for this checkout in Eco mode. Use `disable` with the same script to remove that entry. No system startup settings are changed by setup.

### What you can say

| Goal | Example |
| --- | --- |
| Launch and follow up | “Hey Jarvis, open Chrome” → “YouTube bhi kholo” → “Usme Python tutorial search karo” |
| Adjust and refine | “Volume 40 percent karo” → “Aur thoda badhao” → “Wapas pehle wala karo” |
| Applications | “Jarvis VS Code kholo”, “वी एस कोड खोलो”, “Mujhe Chrome chahiye”, “Open Chrome and VS Code” |
| Display and files | “Brightness thodi kam karo”, “Downloads folder kholo”, “Find my Python PDF” |
| Productivity | “Start coding mode”, “Set a timer for 25 minutes”, “Cancel timer”, “Add a task to complete my assignment”, “What are my pending tasks?” |
| Conversation | “Kaise ho?”, “Python decorators samjhao” → “Isko aur simple language mein samjhao” |
| Control | “Stop”, “Wait”, “Jarvis stop”, “Bas”, “Ruk jao”, “Chup ho jao” |

### Background operation and privacy

- One native runtime belongs to FastAPI. Tabs only subscribe to its state. It handles 16 kHz mono PCM through PipeWire/PulseAudio, bounded pre-roll, an 80 ms wake detector, streaming Silero VAD, local CPU INT8 transcription and native Piper playback. It discards background audio in memory. No continuous Whisper or AI inference runs in standby. The active prompt, latest response and levels are visible to same-user dashboard tabs. There is no saved voice transcript or raw audio archive.
- A GTK microphone window must remain operational. Its loss or missed heartbeat stops capture. Desktop locking pauses the stream, discards pending input and cancels the current turn. Unavailable lock status blocks sensitive actions. The runtime retries a lost input and follows default device changes. **Mic off** before switching to another specific input. To re-enable after an indicator error, disable first.
- The existing command router receives final speech only. It shares the action registry, file restrictions and single generation lock. Read-only commands, approved apps and ordinary controls need no click. New mode recipes show a preview. Unchanged low-risk recipes can reuse their review during the current microphone activation. Sensitive steps always need a fresh decision in the native window within 35 seconds. Speech, AI suggestions and other tabs cannot approve them. The wake word cannot authenticate a speaker. Nearby people or media can trigger ordinary commands. Choose your surroundings accordingly.
- General questions use Ollama. An ambiguous app request can produce a schema-checked suggestion. Say the full command yourself to act on it. A previous action or topic can disambiguate a follow-up until standby. “Wapas pehle wala karo” uses the previous observed volume or brightness from the same conversation. It cannot undo arbitrary operations.
- Tasks synchronize with an open dashboard's browser-local list. With every tab closed, new tasks stay in server memory until a tab receives them. Open the dashboard before disabling or stopping to retain these additions. An existing browser-only list is unavailable until that browser connects. A single voice timer is in memory and ends on disable or shutdown. Alerts wait until an active conversation turn completes and the desktop unlocks.
- Native voice owns input and playback while enabled. Manual push-to-talk and browser speech remain available when it is off. Default speaker playback discards mic audio and adds a 480 ms echo guard. Use **Stop** during playback. For isolated headphones or a working echo-cancelled input, set `JARVIS_HEADSET=true` and restart to allow spoken interruption while playing. This path accepts only stop phrases and can take a silence interval plus transcription time. It cannot run a new command. No guarantee of acoustic echo cancellation on speakers.
- Technical hints, Hindi decoding and script-specific Piper selection help mixed speech. English Lessac handles Latin text and Pratham handles Devanagari. Romanized Hindi pronunciation and short code-switched utterances can be unreliable. Ask for Hindi in Devanagari for Hindi playback. Detailed responses remain on screen. The spoken summary is bounded to 380 characters and skips fenced code.

### Tuning and troubleshooting

Adjust `.env` and restart. The actual microphone input, level, noise estimate, clipping, live wake score, latest transcript and recognition latency are in **Voice**. The score is a model output, not a speaker identity check. Long commands can display an interim transcript after five seconds. Only the final result is actionable.

| Setting | Default | Purpose |
| --- | --- | --- |
| JARVIS_WAKE_THRESHOLD / JARVIS_WAKE_COOLDOWN | 0.5 / 2 s | Increase threshold for false triggers. Lower in small increments for missed wakes. |
| JARVIS_VAD_THRESHOLD / JARVIS_END_MS | 0.45 / 800 | Speech threshold and endpoint silence. Increase silence for longer pauses. |
| JARVIS_LISTEN_SECONDS / JARVIS_COMMAND_SECONDS | 8 / 30 | Time to begin speaking and maximum clip duration |
| JARVIS_PREROLL_MS / JARVIS_FOLLOW_SECONDS | 500 / 12 | Pre-speech buffer rounded to 80 ms blocks and follow-up window |
| JARVIS_WHISPER_MODEL / JARVIS_LANGUAGE | base / auto | Multilingual tiny, base or small. Leave language blank for automatic detection. |
| JARVIS_VOCABULARY | Built-in list | Optional comma-separated names and terms |
| JARVIS_LIVE_PREVIEW | true outside Eco | Best-effort display-only intermediate transcription |
| JARVIS_PIPER_MODEL / JARVIS_HINDI_MODEL | Lessac / Pratham | Local English and Hindi ONNX paths with matching JSON. Use JARVIS_SPEECH_RATE and JARVIS_SPEECH_VOLUME for native audio. |

Run `./setup_voice.sh` after changing the Whisper size. Only the selected model is loaded by the serial worker. If the microphone shows no input, check Ubuntu Sound settings, hardware mute, and `pactl list short sources`. Run the launcher from the desktop user session. For device failures, inspect `pactl get-default-source` and `pactl get-default-sink`. If the indicator cannot start, check `./setup_voice.sh --check`, GTK and the session bus. If audio clips, reduce the input gain. If playback echoes, disable headset mode or use headphones. A cold speech worker can delay the first acknowledgement.

## Manual voice

```bash
.venv/bin/python scripts/download_models.py --whisper base --piper-voice en_US-lessac-medium
./start.sh
```

Set JARVIS_PIPER_MODEL in the ignored .env to the downloaded ONNX path. Use a modern browser with MediaRecorder, Web Audio and microphone permission on loopback. Browser recording begins only on **Push to talk** with native listening off. Finish manually or pause for silence. Capture stops after 60 seconds. The 10 MiB clip is transcribed from a temporary file deleted after processing. Faster-Whisper uses local cached weights, CPU int8, VAD and language detection. A smaller tiny model is available. Download it explicitly before selecting it. The separate hands-free path requires local wake weights and explicit permission.

One serial voice worker loads Whisper and Piper lazily, reuses them across turns and exits after inactivity. A small Python multiprocessing tracker may remain until shutdown. Turn on **Speak responses** for Piper audio. The fallback allows only installed local browser voices for the detected script. English Piper cannot pronounce every Hinglish term. Devanagari needs a Hindi voice. Speech is queued in order with a 700-character budget and at most 16 pending clips per queue and skips fenced code and long lines. **Stop speaking** clears playback while text can continue. Starting a recording stops playback. The entire generated response remains available on screen.

## Using the dashboard

Ask “What is my current RAM usage?”, “Add a task to learn PostgreSQL”, “Mere pending tasks batao”, “Explain Python decorators with an example” and “Ab mujhe ye Hinglish mein samjhao”. Time, date, system, help, tasks and voice controls work without Ollama. Tasks are saved only in this browser's localStorage. Mark and delete them on the task card.

Use the top-right sliders for model, language, length, temperature, context, personality, thinking and voice settings. Changes apply to later turns in this tab. Use Enter to send and Shift+Enter for a new line. Expand the conversation to read longer replies. Copy a response or code block, stop generation, or regenerate the last completed AI reply. **New chat** opens a blank expanded chat. **Clear chat** clears the current view. Both forget the socket's context. Reloading or reconnecting also starts a fresh session. No chat transcript is persisted. The system prompt lives in backend/prompts/system_prompt.txt.

The orb tracks listening, understanding, thinking, generation, playback and errors. Pointer tilt, pause, reduced motion, hidden-tab and offscreen suspension and the static WebGL fallback are preserved. Microphone and Piper levels drive the audio effects. Browser speech uses word boundaries where available.

## Laptop controls

Open **Controls** in the header. The panel shows available memory, disk, charging, active modes, launchers, recent results and performance profiles. Expand **Desktop support** to check detected tools and defaults. Volume and brightness are read on demand. Drag, then press the checkmark to apply. Use Refresh after external changes. The server prints a short capability report at startup. Restart after installing a tool or editing configuration.

### Desktop requirements

The automation router uses the Python standard library with the existing server. There is no automation daemon. Run as your desktop user in the logged-in session, with access to Linux procfs, sysfs and the session bus. Use Ubuntu Software or your distribution's package manager to add only missing components you need. For example, the Ubuntu package for `wpctl` is `wireplumber`. Keep your existing audio stack. JARVIS installs nothing at launch.

| Feature | Ubuntu tools and limits |
| --- | --- |
| Launchers, folders, documents, links | Approved system or Snap executables. `gio` (libglib2.0-bin) or `xdg-open` (xdg-utils) uses your desktop defaults. Trash needs `gio`. |
| Graceful close | Supported GNOME apps exposing a `gapplication` quit action, or one matching X11 window with `wmctrl`. Wayland restricts generic close requests. Unsaved work may need your attention. |
| Volume | `wpctl` (WirePlumber) or `pactl` (pulseaudio-utils) with a default sink. Values are 0–100%. |
| Screen and settings | GNOME Power over `busctl` (systemd) or `brightnessctl` with backlight permission. Brightness is 10–100%. GNOME color preference and notification banners use `gsettings`. |
| Screenshot | `xdg-desktop-portal`, a compatible desktop backend such as xdg-desktop-portal-gnome or xdg-desktop-portal-kde, and Ubuntu system Python with `python3-gi`. A single interactive request saves a timestamped PNG in `~/Pictures/JARVIS`. The portal may also keep its own copy. |
| Media | `playerctl` or `busctl` and an existing MPRIS player. Multiple players can make the selected target ambiguous. |
| Connectivity | `nmcli` (network-manager) reads cached connectivity, active Wi-Fi and local addresses. No scans, credentials or external probes. A limited or unknown result cannot establish internet reachability. |
| Power | `loginctl` and `systemctl` from systemd. Desktop authorization still applies. No password collection or privilege escalation. |
| Metrics and development | Linux counters, optional battery and CPU package sensors, and Git for tracked changes and branch. Process rankings sample this user's processes on request and group by process name. RSS may double-count shared pages. |

### Try a command

Type or explicitly use push-to-talk. These commands have local handlers even without Ollama. Website visits and searches go to your default browser and the selected site will receive the query.

| Intent | English | Hindi or Hinglish |
| --- | --- | --- |
| Launch | Open Chrome · Open VS Code · Launch Firefox · Open my file manager | Chrome chalu karo · VS Code open karo · Terminal kholo · क्रोम खोलो |
| Web | Open my JARVIS GitHub repository · Search Python decorators on Google · Open YouTube and search Python OOP concepts | Google par normalization search karo · Python ka tutorial YouTube pe search karo |
| Files | Create a folder named MCA on Desktop · Create a file named notes.txt · Open Downloads | Desktop pe MCA naam ka folder banao · Downloads folder kholo |
| Sound | Increase volume · Set volume to 50 percent · Mute volume · What is my current volume? | Volume thoda kam karo · Volume 30 percent kar do |
| Display | Set brightness to 60 percent · Enable dark mode · Enable light mode | Brightness kam karo · Brightness badha do |
| Health | Show battery percentage · Show memory usage · Check CPU temperature · Top CPU · JARVIS resource usage | Mere laptop ki battery kitni hai? · RAM kitni use ho rahi hai? · Sabse zyada memory kaun use kar raha hai? |
| Diagnostics | How much storage is available? · Is my internet working? · Which Wi-Fi am I connected to? | Mera laptop slow kyu hai? · Internet chal raha hai kya? |
| Capture and media | Take a screenshot · Open my latest screenshot · Next song · What is currently playing? | Screenshot le lo · Music band karo · Music resume karo |
| Tasks and modes | Start study mode · Start focus mode · Enable Eco mode · Return to normal mode | Aaj ke pending tasks dikhao · Jarvis coding mode chalu karo · Jarvis eco mode chalu karo |
| Multiple steps | Open VS Code and Chrome · Create a folder named Projects and open it · Open GitHub and show my system status | Chrome kholo aur YouTube pe Python search karo |

Other examples include “Show running applications”, “Close Firefox”, “Lock my laptop”, “Put my laptop to sleep”, “Restart my laptop” and “Shutdown my laptop”. Use **Cancel** in the review. “Cancel shutdown” cancels a pending JARVIS confirmation on that connection only. It cannot reverse an action already accepted by the OS.

### Permissions, configuration and limits

1. The dashboard connects directly to loopback. The server checks the Host and matching Origin on port 8765, verifies the peer socket's Linux UID using `/proc/net/tcp*` and allows eight WebSockets. A restricted procfs or proxy can prevent connections. Processes already running as your account are inside this trust boundary. Keep the dashboard private.
2. Only original text or a microphone transcript can request actions. The parser identifies aliases and parameters, validates registered functions and previews the plan before execution. AI output, suggested JSON, webpages and file contents cannot become commands. Conversations have no desktop tools. Natural language support is a finite grammar.
3. Readings, approved launches and trusted bookmarks run directly. A request can also adjust levels, control a player, start a portal request or create an eligible new file. **Review laptop action** requires a fresh click on the same connection within 35 seconds for dashboard commands. Native requests use the desktop window. Review is required for power, locking, closing apps, theme changes, moves, renames, replacements, Trash, organization and mode plans. A spoken “yes” cannot approve anything. The manual performance selector is a direct preference change.
4. Up to five distinct actions run in order. Validation happens first. A failed ordinary step skips the remaining steps. Independent mode steps can report partial success. **Cancel operation** stops future steps, searches and in-progress copies where possible. A program launch or system call already submitted may finish. Completed actions stay in effect. The last ten dashboard results are kept in the tab. Launch acknowledgements indicate that a request was sent. Check the window or save prompt yourself.
5. `backend/config/applications.json` selects allowed launchers and aliases for VS Code, Chrome, Chromium, Firefox, Terminal, File Manager, Calculator, Text Editor, LibreOffice, Spotify, VLC, Postman, pgAdmin, StarUML, Cursor and System Monitor. Each program must match its Python allowlist. A detected running application or immediate repeat can be skipped. `backend/config/bookmarks.json` maps names to trusted HTTP(S) sites on standard ports. Use HTTPS where possible. Raw URL and executable input is unsupported.

### Approved folders

Use Desktop, Documents, Downloads and Pictures under your home directory. Plain names default to Desktop. To opt in to other existing folders set `JARVIS_PROJECT_DIRS=~/Projects:~/Study` in the ignored `.env` and restart. Names are matched by folder basename. Use distinct, non-hidden directories under your home. “Open my JARVIS project” opens the current checkout. Automation cannot edit its contents.

- Try “List Downloads”, “Find my database PDF”, “Show all PDF files in Downloads”, “Show recent files”, “Find large files in Downloads” or “Open Documents/DB.pdf”. Search checks names and metadata only. It visits up to four levels below each root, roughly 4,000 entries or 1.5 seconds, returning up to 20 matches. Large means at least 100 MiB. Listings show up to 30 of the first 150 entries. Hidden paths, symlinks and common dependency, model and build trees are skipped.
- Use “Copy Desktop/notes.txt to Documents”, “Rename Documents/notes.txt to Index.txt”, “Move Documents/Index.txt to Downloads” or “Move Downloads/Index.txt to Trash”. New files are empty text files. Open and change operations on files are limited to supported user-owned documents and media. Executables, hard links, traversal and extension changes are refused. Safe copies require Linux anonymous temporary files. Moves use no-replace renames on the same filesystem.
- “Organize my Downloads folder” previews up to 15 loose files from the first 300 entries into Documents, Images and Media subfolders. Review each path. Existing destinations are skipped during organization. A separately approved replacement puts the old destination in Trash first. Recover it there if the final operation fails. There is no permanent delete, continuous indexing or automatic cleanup.

### Mode recipes

Edit `backend/config/automation_modes.json` and restart. Use one to five registered steps and optional timers up to 180 minutes. Productivity recipes accept `open_path`, `open_app`, `bookmark`, `project_code`, `project_terminal`, `tasks`, `git_status` and `health`. Only timed Focus accepts `dnd`. Eco and Normal accept only their matching performance profile. A missing required application can prevent validation. Remove its step or choose an installed application.

- **Study** defaults to Documents, LeetCode, Text Editor, pending tasks and a 45-minute timer. **Coding** requests the checkout in VS Code, its folder, a terminal, GitHub and pending tasks. **Open my development environment** requests the checkout, editor, repository page, Git branch/status and local health. No Git writes occur.
- **Focus** starts a 25-minute timer with a simplified dashboard and requests GNOME Do Not Disturb. Study and Focus reduce animation and metrics frequency. Use **End mode** to finish. Focus attempts to restore the previous notification setting on timeout, end or disconnect. Check GNOME notification settings after a crash. Ending a mode leaves applications open.
- **Eco** uses lighter rendering and slower monitoring. It attempts to release the idle model last used by this tab and selects the small model for subsequent AI requests. **Normal** ends the active productivity mode and restores the tab's previous non-Eco quality and AI preferences. It leaves created files and direct desktop changes in place.

## Implementation and privacy

- app.py serves the dashboard, GET /health, /metrics, /voice/status, /ai/status and /ws. backend/session.py validates requests and separates live metrics, status, transcription, generation and cancellation. WebSocket clients must send an Origin matching the loopback Host on port 8765. Use increasing positive request IDs per connection. The dashboard ignores stale responses. Existing voice and command events remain available.
- backend/automation/command_router.py checks user input before backend/ai/intent_router.py handles other requests. Local handlers read Linux counters and propose browser task changes. Only the browser confirms a successful save. Model text never enters the action path.
- backend/ai/ai_service.py streams the local /api/chat endpoint. One HTTPX pool serves all tabs, and a single generation lock protects inference and unloading. The server ignores separate reasoning, removes common inline reasoning tags, and checks sentence and line fragments for unsupported machine claims before display or speech. Filters cannot guarantee factual accuracy. Model text is untrusted. The interface disables embedded HTML, links, images and scripts. Only local command results are authoritative.
- backend/ai/conversation.py keeps at most ten completed AI turns per socket. Estimated input tokens and Ollama generation counts reserve space for the system prompt and response. Oldest complete pairs are omitted first. The last 40 messages can appear in the UI. Cancelled turns are excluded from model memory.
- Prompt language cues are counted in the input budget. Small models can switch languages, lose details, or produce incorrect examples. Check important answers and generated code.
- WebSocket status and generation events include ai_ready, ai_unavailable, ai_processing, ai_response_start, ai_response_chunk, ai_response_complete, ai_cancelled, ai_error and ai_unload_result. Timings measure first visible text, total generation, and audio-end to first text for voice. Tokens/s uses Ollama's evaluation count and duration. Watch CPU and RAM in the dashboard. These percentages cover the entire system.
- Private files, models, runtime, recordings, credentials and builds stay outside Git. Avoid putting private data in dist or public. Long-term AI memory is outside Phase 6.

## Phase 6.5 verification

Run from the checkout. These tests require no microphone permission. Use a quiet laptop for benchmarks and run suites sequentially.

```bash
./setup_voice.sh --check
JARVIS_SIMULATE_POWER=1 .venv/bin/python -m unittest discover -s tests
.venv/bin/python tests/voice_lab.py
# Optional after separately fetching the small weights
JARVIS_WHISPER_MODEL=small .venv/bin/python tests/voice_lab.py
# Optional GTK Broadway headless test, in an unlocked Ubuntu desktop session
.venv/bin/python tests/indicator_lab.py
TEST_NOISE=1 .venv/bin/python tests/indicator_lab.py
```

The voice lab synthesizes local test speech, runs real ONNX wake detection, Silero VAD, Piper and Whisper, and replaces the speaker sink and action executor. The headless GTK check uses a private display and synthetic input. It exercises the real indicator, session lock query, IPC and fail-closed shutdown. No physical microphone, speaker, privileged action, real application close, login entry or power action is used.

### Recorded lab results

Ubuntu GNOME Wayland, i5-1240P, Python 3.12.3, CPU ONNX Runtime 1.32.0, Faster-Whisper 1.2.1, Piper 1.9.2. These are short process samples, measured as RSS and percent of one logical CPU core. The browser regression used a separate temporary copy on loopback port 18765 because port 8765 was already in use. Only port references were changed for isolation.

| Workload | Memory | CPU |
| --- | ---: | ---: |
| Server off-mic, 8 s, one WebSocket | 52.19 MiB idle, 52.82 after 120 commands | 0.25% idle |
| Headless synthetic standby, digital silence | 96.04 MiB backend + 52.60 MiB GTK | 0.37% + 0.00% |
| Headless synthetic standby, generated noise | 96.74 MiB backend + 52.12 MiB GTK | 4.75% + 0.00% |
| Active base voice worker, sampled after six clips | 485.60 MiB | 296.37% during batch |
| Active small voice worker, separate run | 1018.88 MiB | 270.80% during batch |

The standby sample excludes actual hardware input and a running HTTP listener. Digital silence fell from 5.12% to 0.37% by reusing an identical silent model window. Nonzero audio still runs the detector on every frame. The noisy sample exceeded the 3% goal. No Ollama models loaded during the 120 direct requests. Time, RAM and battery p95 latencies were 1.44, 1.54 and 1.07 ms. The separate push-to-talk worker exited on the five-second idle test.

- On a small fixture set, 3/3 wake examples triggered with 0/8 unrelated activations, both clean and with added synthetic noise. This cannot estimate false wakes per hour. The fixtures use one English voice and reuse the same phrases. They do not predict real-room or accent accuracy.
- Base and small each matched the expected action type on four English samples and missed two short Hindi commands in the comparison. Hindi script and Hinglish routing have independent text tests. Speech accuracy remains a limitation. Base is the recommended starting point for this laptop. Only base and small were benchmarked. The final base trial took 1.99–2.38 s for English recognition and 3.27–3.87 s for Hindi. The comparison small trial took 5.95–8.11 s and 10.20–10.93 s respectively.
- With a warmed worker, measured from end of the synthesized clip to the mocked playback call, acknowledgement took 805 ms. A follow-up time question took 2.57 s and an inline wake plus time question took 2.48 s. Both returned a verified time with no model generation. There is no measured physical speaker latency or hardware success rate.

### Guided real-microphone acceptance

1. After setup, enable only when ready. Confirm the GTK indicator, choose an input, check that speech moves the meter and quiet does not clip. Position the laptop where you normally use it. Leave the dashboard in the background or close it.
2. Try “Hey Jarvis” ten times in quiet and ten with moderate room noise. For each trial wait for standby first. Count correct acknowledgements. Observe a separate period without speaking the phrase and note unintended wakes and elapsed minutes. Do not use recorded voices to approve actions.
3. Try “Hey Jarvis, kaise ho?”, “Hey Jarvis, open Chrome”, “Jarvis VS Code kholo”, “YouTube par Python tutorial search karo”, “Battery kitni hai?” and “Downloads folder kholo”. Use the full wake phrase again after standby. Only if ready for level changes, note the previous values, try “Volume 40 percent karo” and “Brightness thodi kam karo”, then restore them.
4. Review “Start coding mode”. Ask “Python decorators samjhao”, “Isko aur simple language mein samjhao”, “Jarvis stop” and “Thank you Jarvis”. Use headphones for interruption tests. Check the privacy window survives browser closure, pauses on lock and recovers after unlock. Disable the microphone and verify the desktop input indicator disappears.
5. Compare each spoken command with the transcript, intended action and actual result separately. Record matches divided by attempts, false wakes per hour, the recognition latency shown in Voice, and time from end of speech to audible response. Use these physical observations to adjust thresholds. No raw recordings are needed.

## Repeatable checks

```bash
npm run build
JARVIS_SIMULATE_POWER=1 .venv/bin/python -m unittest discover -s tests -v
# Start with the project stopped. This test needs a free port 8765.
JARVIS_SIMULATE_POWER=1 .venv/bin/python tests/startup.py
JARVIS_TEST_NO_CAPTURE=1 JARVIS_SIMULATE_POWER=1 JARVIS_WHISPER_IDLE=5 ./start.sh
```

In another terminal, run the following sequentially to avoid competing for the model.

```bash
.venv/bin/python tests/resources.py --desktop
.venv/bin/python tests/resources.py --automation
npm run test:render
TEST_ECO=1 npm run test:render
TEST_PAUSED=1 npm run test:render
.venv/bin/python tests/resources.py --piper
.venv/bin/python tests/resources.py --whisper
.venv/bin/python tests/resources.py --voice-cycle
npm run test:browser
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

### Phase 6 measurements

Measured locally on Ubuntu 24.04.5, GNOME Wayland, i5-1240P and 16 GB RAM. The baseline was the existing automation draft at `c596c27`. Each column is a sample on a working laptop, so small changes can be noise. RSS is in MiB. CPU is percent of one logical core, including values above 100% for multiple threads. Browser RSS groups same-type processes and includes shared memory. Do not sum the rows as unique memory.

| Workload | Earlier RSS → Phase 6 RSS | Earlier CPU → Phase 6 CPU |
| --- | ---: | ---: |
| FastAPI, one idle WebSocket for 8 s | 52.98 → 53.38 | 0.50% → 0.37% |
| FastAPI, 120 consecutive requests, RSS after 2 s | 53.49 → 53.91 | 84.11% → 84.42% during burst |
| Ollama daemon, idle without a model | 50.82 → 51.62 | 0.00% → 0.00% |
| Chrome Balanced renderer | 399.9 → 393.3 | 8.1% → 10.9% |
| Chrome Balanced GPU process | 121.4 → 120.7 | 72.7% → 60.9% |
| Chrome Eco renderer | 407.7 → 402.3 | 6.2% → 7.1% |
| Chrome Eco GPU process | 122.1 → 120.8 | 25.5% → 21.6% |
| Faster-Whisper base CPU INT8, standalone transcription | 266.26 → 266.27 | 273.20% → 270.22% |
| Piper Lessac medium, standalone synthesis | 185.39 → 183.85 | 117.39% → 116.28% |
| Automation imports, incremental over core imports | +0.37 → +0.38 | No separate idle process |

- Time, RAM and battery were each requested 40 times. WebSocket median / p95 in milliseconds were 0.63 / 1.00 → 0.27 / 0.48, 0.68 / 1.12 → 0.31 / 0.62 and 0.61 / 0.92 → 0.42 / 1.45 respectively. No model was resident before or after either run. Idle backend memory and CPU were below the 200 MB and 3% goals. Sampled dispatch stayed below 300 ms at p95. Launch time, disk I/O, portal interaction and human approval are separate.
- A repeat after the final command grammar changes with the regular voice timeout measured 53.73 MiB and 0.50% CPU idle, settling at 54.11 MiB after 120 commands (73.36% CPU during the burst). Median / p95 milliseconds were 0.62 / 0.94 for time, 0.46 / 0.80 for RAM and 0.60 / 1.18 for battery. Ollama stayed empty at 52.04 MiB and 0% CPU. There was no consistent idle CPU reduction and backend RSS rose slightly.
- A separate process ran 1,000 cached battery actions. Earlier RSS rose from 42.50 to 42.63 MiB and Phase 6 from 43.09 to 43.21 MiB. Mean times were 0.0145 and 0.0172 ms. CPU samples of 137.91% and 116.49% over 15–17 ms are dominated by scheduler tick rounding. They are unsuitable for estimating sustained CPU. There is no polling automation service.
- Headless Chrome used SwiftShader in an isolated 1366 × 768 profile for 8 seconds. Phase 6 counted 12.0 FPS Balanced, 6.0 Eco and 0.0 paused, matching the software fallback. The paused GPU process used 0.7% CPU. The hardware targets of 30, 15 and 60 FPS need an accelerated browser check on Iris Xe. Changing profiles mainly affected CPU in this test. Eco renderer RSS was higher than Balanced.
- A synthetic voice round trip took the shared worker to 397.26 → 397.76 MiB. The worker exited on the five-second test timeout in both runs, leaving only the small multiprocessing tracker (11.97 → 12.05 MiB) until shutdown. Voice and model workloads are separate from backend idle.

The local qwen3:1.7b regression used a 2,048-token context. Ollama reported 1,573.2 MiB resident. Explicit unload, a three-second idle timeout and immediate Eco release each cleared the model. The live checks cover prompt keywords, streaming, cancellation and synthetic speech. They do not grade language accuracy.

### Manual desktop check

1. Start with `JARVIS_SIMULATE_POWER=1 ./start.sh`. This flag simulates power requests only. Open Controls, inspect Desktop support and use “Show battery percentage”. Try “Open calculator” when you want a window.
2. Use an expendable folder under Desktop for file commands. Inspect a move preview and cancel. Request “Restart my laptop” and cancel the review. No approval is needed to test cancellation.
3. When ready, request one screenshot, approve or cancel the desktop prompt and verify the reported path. Only if desired, try a small volume or brightness adjustment and restore the original value.
4. Check Balanced, Eco and High in an accelerated browser. Use the browser's frame meter and verify the orb stops when paused or hidden. Test Focus notifications only if you want to change them temporarily. End the mode and check restoration.
