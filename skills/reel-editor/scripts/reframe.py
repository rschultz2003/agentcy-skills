#!/usr/bin/env python3
"""Reframe video to 9:16 (1080x1920) using a configurable horizontal static crop."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import (  # noqa: E402
    TARGET_HEIGHT,
    TARGET_WIDTH,
    compute_edl_hash,
    read_json,
    validate_output_not_source,
    write_json,
)


def build_reframe_filter(x_offset: float = 0.5) -> str:
    """Return an ffmpeg filter expression for static 9:16 crop/scale."""
    clamped = max(0.0, min(1.0, float(x_offset)))
    return (
        f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_WIDTH}:{TARGET_HEIGHT}:"
        f"(iw-{TARGET_WIDTH})*{clamped:.4f}:(ih-{TARGET_HEIGHT})*0.5,"
        f"setsar=1"
    )


def prepare_reframe_spec(
    edl: dict[str, Any],
    work_dir: Path,
    x_offset: float | None = None,
) -> dict[str, Any]:
    """Write reframe_spec.json in work_dir for single-encode render.py."""
    resolved_x = (
        float(x_offset)
        if x_offset is not None
        else float(edl.get("settings", {}).get("x_offset", 0.5))
    )
    resolved_x = max(0.0, min(1.0, resolved_x))
    spec = {
        "edl_hash": compute_edl_hash(edl),
        "target_width": TARGET_WIDTH,
        "target_height": TARGET_HEIGHT,
        "x_offset": resolved_x,
        "mode": "static crop, default, not measured",
        "filter": build_reframe_filter(resolved_x),
    }
    write_json(work_dir / "reframe_spec.json", spec)
    return spec


def run_standalone_reframe(
    in_path: Path,
    out_path: Path,
    x_offset: float = 0.5,
    source_path: str | Path | None = None,
) -> None:
    validate_output_not_source(in_path, out_path)
    if source_path is not None:
        validate_output_not_source(source_path, out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vf = build_reframe_filter(x_offset)
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(in_path),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reframe video to 1080x1920 (9:16) with static horizontal crop."
    )
    parser.add_argument("--edl", type=Path, required=True, help="Path to edl.json.")
    parser.add_argument("--in", dest="in_video", type=Path, default=None, help="Input video.")
    parser.add_argument("--out", type=Path, default=None, help="Output reframed video.")
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="Pipeline mode: write reframe_spec.json for single-encode render.py.",
    )
    parser.add_argument(
        "--x-offset",
        type=float,
        default=None,
        help="Horizontal crop anchor 0.0 (left) to 1.0 (right). Defaults to EDL setting (0.5).",
    )
    args = parser.parse_args(argv)

    edl = read_json(args.edl)
    if args.work_dir is not None:
        work_dir = args.work_dir.expanduser().resolve()
        spec = prepare_reframe_spec(edl, work_dir, x_offset=args.x_offset)
        print(
            f"Prepared reframe spec (x_offset={spec['x_offset']:.2f}, {spec['mode']}) -> "
            f"{work_dir / 'reframe_spec.json'}"
        )
        return 0

    if args.in_video is None or args.out is None:
        parser.error("Provide either --work-dir DIR or both --in VIDEO and --out VIDEO.")

    resolved_x = (
        float(args.x_offset)
        if args.x_offset is not None
        else float(edl.get("settings", {}).get("x_offset", 0.5))
    )
    try:
        run_standalone_reframe(
            args.in_video.expanduser().resolve(),
            args.out.expanduser().resolve(),
            x_offset=resolved_x,
            source_path=edl.get("source", {}).get("path"),
        )
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    print(f"Wrote 1080x1920 reframed video -> {args.out.expanduser().resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
