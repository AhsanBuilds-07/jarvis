#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python || ! -f .venv/pyvenv.cfg ]]; then
  echo "Run python3 -m venv .venv, then .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi
exec .venv/bin/python -m scripts.setup_voice "$@"
