#!/usr/bin/env python3
"""Inspect a source video clip (duration, rotation-aware resolution, orientation, audio)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import probe_video, validate_output_not_inputs, write_json  # noqa: E402


def export_reference_frames(video_path: Path, duration: float, out_dir: Path) -> list[str]:
    """Export 3 evenly spaced reference frames (start/mid/end) as PNGs for crop review."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if duration <= 0:
        timestamps = [0.0]
    else:
        timestamps = [
            round(max(0.0, duration * 0.1), 3),
            round(max(0.0, duration * 0.5), 3),
            round(max(0.0, duration * 0.85), 3),
        ]
    exported: list[str] = []
    labels = ("start", "mid", "end")
    for label, ts in zip(labels, timestamps):
        dest = out_dir / f"frame_{label}.png"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(dest),
        ]
        subprocess.run(cmd, check=True)
        exported.append(str(dest))
    return exported


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Probe a video clip for duration, resolution, orientation, fps, and audio."
    )
    parser.add_argument("video", type=Path, help="Path to source video file.")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional path to write inspection metadata as JSON.",
    )
    parser.add_argument(
        "--export-frames",
        type=Path,
        default=None,
        help="Optional directory to export 3 sample PNG frames (start/mid/end) for crop review.",
    )
    args = parser.parse_args(argv)

    video = args.video.expanduser().resolve()
    try:
        validate_output_not_inputs([video], args.out)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    meta = probe_video(video)

    if args.export_frames is not None:
        frames = export_reference_frames(
            video,
            float(meta["duration"]),
            args.export_frames.expanduser().resolve(),
        )
        meta["exported_frames"] = frames

    if args.out is not None:
        write_json(args.out, meta)

    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
