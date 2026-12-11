#!/usr/bin/env python3
"""Transcribe a video locally with faster-whisper (word-level timestamps, offline only)."""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import probe_video, validate_output_not_inputs, write_json  # noqa: E402


def extract_mono_wav(video_path: Path, dest_wav: Path) -> None:
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(dest_wav),
    ]
    subprocess.run(cmd, check=True)


def transcribe_video(
    video_path: Path,
    model_name: str = "small",
    language: str | None = None,
) -> dict[str, Any]:
    setup_script = SCRIPT_DIR / "setup.py"
    if importlib.util.find_spec("faster_whisper") is None:
        raise SystemExit(
            "faster-whisper is not installed.\n"
            "Run: python3 -m pip install faster-whisper\n"
            f"Then cache the model: python3 {setup_script} --download-model --model {model_name}"
        )

    from faster_whisper import WhisperModel

    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8", local_files_only=True)
    except Exception as exc:
        raise SystemExit(
            f"Local Whisper model '{model_name}' is not cached (network calls are disabled "
            f"during editing).\n"
            f"Run once to cache it locally:\n"
            f"  python3 {setup_script} --download-model --model {model_name}"
        ) from exc

    meta = probe_video(video_path)
    if not meta["has_audio"]:
        return {"language": language or "unknown", "duration": meta["duration"], "words": []}

    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "audio.wav"
        extract_mono_wav(video_path, wav_path)
        segments, info = model.transcribe(
            str(wav_path),
            language=language,
            word_timestamps=True,
            vad_filter=True,
        )
        words: list[dict[str, Any]] = []
        for seg in segments:
            for w in seg.words or []:
                text = str(w.word).strip()
                if not text:
                    continue
                words.append(
                    {
                        "text": text,
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                    }
                )

    detected_lang = getattr(info, "language", None) or language or "unknown"
    return {
        "language": detected_lang,
        "duration": meta["duration"],
        "words": words,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate word-level timestamps locally with faster-whisper (offline only)."
    )
    parser.add_argument("video", type=Path, help="Path to source video.")
    parser.add_argument("--out", type=Path, required=True, help="Output transcript JSON path.")
    parser.add_argument(
        "--model",
        default="small",
        help="Cached faster-whisper model name (default: small).",
    )
    parser.add_argument(
        "--language",
        default=None,
        help="Optional ISO language code (e.g. en). Omit for auto-detect.",
    )
    args = parser.parse_args(argv)

    video = args.video.expanduser().resolve()
    if not video.is_file():
        raise SystemExit(f"Video file not found: {video}")
    try:
        validate_output_not_inputs([video], args.out)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc

    payload = transcribe_video(video, model_name=args.model, language=args.language)
    out_path = write_json(args.out, payload)
    print(
        f"Saved transcript ({len(payload['words'])} words, "
        f"lang={payload['language']}) -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
