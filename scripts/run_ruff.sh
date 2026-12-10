#!/usr/bin/env bash
set -euo pipefail

if command -v ruff >/dev/null 2>&1; then
  RUFF_BIN="$(command -v ruff)"
else
  VENV_DIR="/tmp/agentcy-skills-dev-venv"
  RUFF_BIN="$VENV_DIR/bin/ruff"
  if [ ! -x "$VENV_DIR/bin/pip" ]; then
    python3 -m venv "$VENV_DIR"
  fi
  if [ ! -x "$RUFF_BIN" ]; then
    "$VENV_DIR/bin/pip" install --quiet ruff
  fi
fi

RUFF_CACHE_DIR="${RUFF_CACHE_DIR:-/tmp/agentcy-skills-ruff-cache}" "$RUFF_BIN" check .
