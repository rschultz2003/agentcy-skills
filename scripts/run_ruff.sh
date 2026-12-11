#!/usr/bin/env bash
set -euo pipefail

if command -v ruff >/dev/null 2>&1; then
  RUFF_BIN="$(command -v ruff)"
else
  CACHE_ROOT="${TMPDIR:-/tmp}/agentcy-skills-ruff-$(id -u)"
  VENV_DIR="$CACHE_ROOT/venv"
  LOCK_DIR="$CACHE_ROOT/init.lock"
  RUFF_BIN="$VENV_DIR/bin/ruff"

  if [ ! -x "$RUFF_BIN" ]; then
    mkdir -p "$CACHE_ROOT"
    waited=0
    lock_held=0
    cleanup_lock() {
      if [ "$lock_held" -eq 1 ]; then
        rm -rf "$LOCK_DIR" 2>/dev/null || true
        lock_held=0
      fi
    }
    while true; do
      if mkdir "$LOCK_DIR" 2>/dev/null; then
        lock_held=1
        trap cleanup_lock EXIT
        printf '%s\n' "$$" > "$LOCK_DIR/pid"
        break
      fi
      if [ -x "$RUFF_BIN" ]; then
        break
      fi
      if [ -f "$LOCK_DIR/pid" ]; then
        lock_pid="$(cat "$LOCK_DIR/pid" 2>/dev/null || true)"
        if [[ "$lock_pid" =~ ^[0-9]+$ ]] && ! kill -0 "$lock_pid" 2>/dev/null; then
          rm -rf "$LOCK_DIR" 2>/dev/null || true
          continue
        fi
      fi
      if [ "$waited" -ge 120 ]; then
        echo "run_ruff.sh: timed out waiting for venv lock at $LOCK_DIR" >&2
        exit 1
      fi
      sleep 1
      waited=$((waited + 1))
    done

    if [ ! -x "$RUFF_BIN" ]; then
      STAGE_DIR="$CACHE_ROOT/venv.stage.$$"
      rm -rf "$STAGE_DIR"
      python3 -m venv "$STAGE_DIR"
      "$STAGE_DIR/bin/pip" install --quiet ruff
      rm -rf "$VENV_DIR"
      mv "$STAGE_DIR" "$VENV_DIR"
    fi
    cleanup_lock
    trap - EXIT
  fi
fi

RUFF_CACHE_DIR="${RUFF_CACHE_DIR:-${TMPDIR:-/tmp}/agentcy-skills-ruff-cache-$(id -u)}" "$RUFF_BIN" check .
