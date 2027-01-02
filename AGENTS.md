# JARVIS development

This is Ahsan's Linux desktop assistant. Keep React and Python development approachable. Explain significant changes in simple Hinglish when requested.

## Phase workflow

- Preserve local edits. Check status, branch and remote before work.
- Keep each phase independently runnable. Verify the build, test the affected features and update README.md.
- Review staged files. Exclude secrets, local user data, models and build products.
- Commit each completed phase separately. Push it to the agreed GitHub repository and verify the remote commit before starting the next phase. Never force push. Report blockers accurately.

## Roadmap

1. React dashboard, tasks and Linux metrics.
2. Interactive 3D core with reduced motion support.
3. Python FastAPI backend and live events.
4. Voice input and speech output.
5. Local model integration.
6. Allowlisted desktop actions with confirmation for sensitive changes.
7. Persistent memory and document search.

Target an i5-1240P laptop with 16 GB RAM and integrated graphics. Keep the server on loopback. Avoid microphone or camera capture until explicitly enabled.

## Phase 5 progress

- Local Ollama, per-socket memory, streaming chat, voice playback, settings and lifecycle scripts are implemented. Keep model and speech processing on loopback and validate the selected local tag. Some qwen3:4b releases require thinking. The documented switchable 4B quantization handles direct replies when installed.
- Run the automated, browser and real-model checks separately as described in README.md. The browser tests use synthetic input without opening a physical microphone.
- Fresh Phase 5 defaults are qwen3:1.7b, 2048 context tokens, 120 seconds idle and Balanced rendering. Respect existing .env overrides. Setup pulls one tag only. Eco uses 1.7B and defaults to immediate unloading.
- Share one HTTP pool and one generation lock. Verify the selected local tag before generation or unload. Keep language examples inside the context budget and out of saved turns.
- Test residency only with an idle Ollama service. For real CPU and memory numbers, record the model, context and measurement interval separately from headless rendering and voice worker memory.

## Phase 6 desktop automation

- Route only original commands, explicit push-to-talk transcripts and final opt-in native transcripts through backend/automation. Keep the action registry separate from AI responses. Preserve same-user loopback, exact Host and Origin, single-use confirmation, and cancellation checks.
- Validate JSON aliases, bookmarks and mode steps against fixed capabilities. Keep file operations inside approved folders, bound searches, preview replacements and use Trash. Never use the assistant to run arbitrary shell input or escalate privileges.
- Reuse the existing session, shared metrics and bounded voice worker. Keep ordinary requests usable when Ollama is offline. Avoid background process or file scans.
- Use JARVIS_SIMULATE_POWER=1 in tests. Mock all sensitive effects and desktop interactions, use temporary directories for file tests and synthetic input for voice tests. Check the production build, startup, browser, command latency and idle resources as described in README.md.
- Keep personal history, screenshots and local configuration out of Git. Phase 7 persistent memory and document search are out of scope until requested.
## Phase 6.5 native voice

- A single FastAPI-owned HandsFree instance may use the native microphone only after explicit dashboard consent. Treat an existing .env wake flag as insufficient. Preserve the separate GTK indicator, fail closed on unknown desktop lock state and suspend input on lock or indicator failure.
- Permit only final local transcripts from the active voice turn into the trusted user request path. Never dispatch interim transcripts, echoed speech, model output or stop-only audio. Native sensitive confirmations use a fresh token over the private indicator pipes. Keep dashboard confirmations connection-bound.
- Keep synthetic tests independent of real hardware. Use JARVIS_TEST_NO_CAPTURE=1 for server tests and JARVIS_SIMULATE_POWER=1. Never record physical audio, enable login startup or opt in on the user's behalf. Run the model lab and GTK check separately from the regular tests.
- Keep audio bounded, off disk for native speech and out of logs. Use one serial speech worker, one inference lock and a bounded in-memory follow-up context. Keep Phase 7 out of scope.
