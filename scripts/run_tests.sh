#!/usr/bin/env bash
# Run the test suite with a Python that has the test dependencies.
#
#   bash scripts/run_tests.sh              unit and hygiene tests
#   bash scripts/run_tests.sh --pipeline   end-to-end tests (need ffmpeg)
#
# The reel-editor tests need numpy, Pillow and onnxruntime. If the system python3
# already has them it is used as is. Otherwise a small virtual environment is built once
# in the temp folder and reused, so nothing is installed system-wide.
set -euo pipefail

NEEDS="import numpy, PIL, onnxruntime"
PY_BIN="$(command -v python3)"

if ! "$PY_BIN" -c "$NEEDS" >/dev/null 2>&1; then
  CACHE_ROOT="${TMPDIR:-/tmp}/agentcy-skills-tests-$(id -u)"
  VENV_DIR="$CACHE_ROOT/venv"
  LOCK_FILE="$CACHE_ROOT/init.lock"
  mkdir -p "$CACHE_ROOT"
  python3 -B - "$LOCK_FILE" "$VENV_DIR" "$NEEDS" <<'PY'
import fcntl
import shutil
import subprocess
import sys
from pathlib import Path

lock_path, venv_dir, needs = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
venv_python = venv_dir / "bin" / "python"


def ready() -> bool:
    if not venv_python.is_file():
        return False
    return subprocess.run([str(venv_python), "-c", needs], capture_output=True).returncode == 0


with lock_path.open("a+b") as lock_fh:
    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
    if not ready():
        stage_dir = venv_dir.parent / "venv.stage"
        shutil.rmtree(stage_dir, ignore_errors=True)
        try:
            subprocess.run([sys.executable, "-m", "venv", str(stage_dir)], check=True)
            subprocess.run(
                [str(stage_dir / "bin" / "pip"), "install", "--quiet", "numpy", "pillow", "onnxruntime"],
                check=True,
            )
            shutil.rmtree(venv_dir, ignore_errors=True)
            stage_dir.rename(venv_dir)
        except Exception:
            shutil.rmtree(stage_dir, ignore_errors=True)
            raise
PY
  PY_BIN="$VENV_DIR/bin/python"
fi

if [ "${1:-}" = "--pipeline" ]; then
  exec "$PY_BIN" -B -m unittest tests/pipeline/e2e_pipeline.py -v
fi
exec "$PY_BIN" -B -m unittest discover -s tests -t . -p "test_*.py" -v
