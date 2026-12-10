#!/usr/bin/env python3
"""Check local dependencies for reel-editor and optionally cache a Whisper model.

Prints exact install commands for any missing dependency so editing stays 100%
free, local, and offline.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

REQUIRED_FILTERS: tuple[str, ...] = (
    "silencedetect",
    "overlay",
    "crop",
    "scale",
    "concat",
    "afade",
    "zoompan",
)
REQUIRED_ENCODERS: tuple[str, ...] = ("libx264", "aac")


def _parse_version_tuple(version_str: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in version_str.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def check_python() -> dict[str, Any]:
    ver = sys.version_info
    ok = (ver.major, ver.minor) >= (3, 10)
    return {
        "name": "python",
        "ok": ok,
        "version": f"{ver.major}.{ver.minor}.{ver.micro}",
        "install": None if ok else "Install Python 3.10+ (macOS: brew install python@3.12)",
    }


def check_ffmpeg() -> dict[str, Any]:
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        return {
            "name": "ffmpeg",
            "ok": False,
            "missing_filters": list(REQUIRED_FILTERS),
            "missing_encoders": list(REQUIRED_ENCODERS),
            "install": "macOS: brew install ffmpeg | Ubuntu/Debian: sudo apt-get install -y ffmpeg",
        }

    flt_proc = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-filters"],
        capture_output=True,
        text=True,
        check=False,
    )
    enc_proc = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        check=False,
    )
    flt_text = flt_proc.stdout + flt_proc.stderr
    enc_text = enc_proc.stdout + enc_proc.stderr

    missing_filters = [f for f in REQUIRED_FILTERS if f not in flt_text]
    missing_encoders = [e for e in REQUIRED_ENCODERS if e not in enc_text]
    ok = not missing_filters and not missing_encoders
    return {
        "name": "ffmpeg",
        "ok": ok,
        "ffmpeg": ffmpeg_bin,
        "ffprobe": ffprobe_bin,
        "missing_filters": missing_filters,
        "missing_encoders": missing_encoders,
        "install": (
            None
            if ok
            else "Install standard ffmpeg with libx264 and aac "
            "(macOS: brew install ffmpeg | Ubuntu/Debian: sudo apt-get install -y ffmpeg)"
        ),
    }


def check_pillow() -> dict[str, Any]:
    if importlib.util.find_spec("PIL") is None:
        return {
            "name": "pillow",
            "ok": False,
            "version": None,
            "install": "python3 -m pip install 'pillow>=10.1'",
        }
    import PIL

    version = getattr(PIL, "__version__", "0.0")
    ok = _parse_version_tuple(version) >= (10, 1)
    return {
        "name": "pillow",
        "ok": ok,
        "version": version,
        "install": None if ok else "python3 -m pip install --upgrade 'pillow>=10.1'",
    }


def check_faster_whisper() -> dict[str, Any]:
    if importlib.util.find_spec("faster_whisper") is None:
        return {
            "name": "faster-whisper",
            "ok": False,
            "version": None,
            "install": "python3 -m pip install faster-whisper",
        }
    import faster_whisper

    version = getattr(faster_whisper, "__version__", "unknown")
    return {
        "name": "faster-whisper",
        "ok": True,
        "version": version,
        "install": None,
    }


def check_whisper_model(model_name: str) -> dict[str, Any]:
    script_path = Path(__file__).resolve()
    download_cmd = f"python3 {script_path} --download-model --model {model_name}"
    if importlib.util.find_spec("faster_whisper") is None:
        return {
            "name": f"whisper-model:{model_name}",
            "ok": False,
            "cached": False,
            "install": f"python3 -m pip install faster-whisper && {download_cmd}",
        }
    try:
        from faster_whisper import WhisperModel

        WhisperModel(model_name, device="cpu", compute_type="int8", local_files_only=True)
        return {
            "name": f"whisper-model:{model_name}",
            "ok": True,
            "cached": True,
            "install": None,
        }
    except Exception:
        return {
            "name": f"whisper-model:{model_name}",
            "ok": False,
            "cached": False,
            "install": download_cmd,
        }


def download_whisper_model(model_name: str) -> None:
    if importlib.util.find_spec("faster_whisper") is None:
        raise SystemExit(
            "faster-whisper is not installed. Run: python3 -m pip install faster-whisper"
        )
    from faster_whisper import WhisperModel

    print(f"Downloading and caching Whisper model '{model_name}' for offline use...", flush=True)
    WhisperModel(model_name, device="cpu", compute_type="int8", local_files_only=False)
    print(f"Cached Whisper model '{model_name}' successfully.", flush=True)


def run_checks(model_name: str) -> dict[str, Any]:
    checks = [
        check_python(),
        check_ffmpeg(),
        check_pillow(),
        check_faster_whisper(),
        check_whisper_model(model_name),
    ]
    all_ok = all(item["ok"] for item in checks)
    return {"ok": all_ok, "model": model_name, "checks": checks}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify local dependencies for reel-editor and optionally cache Whisper models."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run dependency checks (default behavior).",
    )
    parser.add_argument(
        "--model",
        default="small",
        help="Local Whisper model name to verify or download (default: small).",
    )
    parser.add_argument(
        "--download-model",
        action="store_true",
        help="Download and cache the selected Whisper model so editing stays offline.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit check results as JSON.",
    )
    args = parser.parse_args(argv)

    if args.download_model:
        download_whisper_model(args.model)

    report = run_checks(args.model)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("=== reel-editor setup check ===")
        for item in report["checks"]:
            status = "OK" if item["ok"] else "MISSING"
            detail = f" ({item['version']})" if item.get("version") else ""
            print(f"  [{status:7s}] {item['name']}{detail}")
            if not item["ok"] and item.get("install"):
                print(f"            Install: {item['install']}")
        if report["ok"]:
            print("All dependencies ready for offline editing.")
        else:
            print("One or more dependencies are missing. Run the commands above.")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
