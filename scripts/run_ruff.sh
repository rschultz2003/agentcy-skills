#!/usr/bin/env bash
set -euo pipefail

if command -v ruff >/dev/null 2>&1; then
  RUFF_BIN="$(command -v ruff)"
else
  CACHE_ROOT="${TMPDIR:-/tmp}/agentcy-skills-ruff-$(id -u)"
  VENV_DIR="$CACHE_ROOT/venv"
  LOCK_FILE="$CACHE_ROOT/init.lock"
  RUFF_BIN="$VENV_DIR/bin/ruff"

  if [ ! -x "$RUFF_BIN" ]; then
    mkdir -p "$CACHE_ROOT"
    python3 -B - "$LOCK_FILE" "$VENV_DIR" "$RUFF_BIN" <<'PY'
import fcntl
import os
import shutil
import subprocess
import sys
from pathlib import Path

lock_path = Path(sys.argv[1])
venv_dir = Path(sys.argv[2])
ruff_bin = Path(sys.argv[3])

with lock_path.open("a+b") as lock_fh:
    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
    if not (ruff_bin.is_file() and os.access(ruff_bin, os.X_OK)):
        stage_dir = venv_dir.parent / f"venv.stage.{os.getpid()}"
        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        try:
            py_bin = shutil.which("python3") or sys.executable
            subprocess.run([py_bin, "-m", "venv", str(stage_dir)], check=True)
            pip_bin = stage_dir / "bin" / "pip"
            subprocess.run([str(pip_bin), "install", "--quiet", "ruff"], check=True)
            if venv_dir.exists():
                shutil.rmtree(venv_dir)
            stage_dir.rename(venv_dir)
        except Exception:
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)
            raise
PY
  fi
fi

RUFF_CACHE_DIR="${RUFF_CACHE_DIR:-${TMPDIR:-/tmp}/agentcy-skills-ruff-cache-$(id -u)}" "$RUFF_BIN" check .
