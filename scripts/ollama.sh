#!/usr/bin/env bash
# Use a project-local CPU install when present. Never contact a remote daemon.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1
export OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1
if [[ -x "$root/.runtime/ollama/bin/ollama" ]]; then
  export HOME="$root/.runtime" OLLAMA_MODELS="$root/models/ollama"
  exec "$root/.runtime/ollama/bin/ollama" "$@"
fi
if ! command -v ollama >/dev/null; then
  echo 'Install Ollama first. See https://docs.ollama.com/linux' >&2
  exit 1
fi
exec ollama "$@"
