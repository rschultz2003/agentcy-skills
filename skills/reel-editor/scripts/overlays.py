#!/usr/bin/env python3
"""Validate and prepare user-supplied image or video overlays from edl.json."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import (  # noqa: E402
    compute_edl_hash,
    is_image_path,
    parse_overlay_arg,
    read_json,
    validate_output_not_source,
    write_json,
)


def prepare_overlays_spec(
    edl: dict[str, Any],
    work_dir: Path,
    extra_overlays: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate overlay assets and write overlays_spec.json in work_dir."""
    combined = list(edl.get("overlays", [])) + list(extra_overlays or [])
    validated: list[dict[str, Any]] = []

    for item in combined:
        path = Path(item["path"]).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Overlay asset not found: {path}")
        start = float(item["start"])
        end = float(item["end"])
        if end <= start or start < 0:
            raise ValueError(f"Invalid overlay timing ({start} to {end}) for {path}")
        validated.append(
            {
                "path": str(path),
                "kind": "image" if is_image_path(path) else "video",
                "start": round(start, 3),
                "end": round(end, 3),
                "max_width": int(item.get("max_width", 880)),
                "max_height": int(item.get("max_height", 760)),
                "y": int(item.get("y", 420)),
            }
        )

    spec = {"edl_hash": compute_edl_hash(edl), "count": len(validated), "overlays": validated}
    write_json(work_dir / "overlays_spec.json", spec)
    return spec


def run_standalone_overlays(
    edl: dict[str, Any],
    in_video: Path,
    out_video: Path,
    extra_overlays: list[dict[str, Any]] | None = None,
) -> None:
    validate_output_not_source(in_video, out_video)
    if edl.get("source", {}).get("path"):
        validate_output_not_source(edl["source"]["path"], out_video)
    out_video.parent.mkdir(parents=True, exist_ok=True)

    combined = list(edl.get("overlays", [])) + list(extra_overlays or [])
    if not combined:
        shutil.copy2(in_video, out_video)
        return

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(in_video)]
    filter_lines: list[str] = []
    current_label = "[0:v]"
    for idx, item in enumerate(combined, start=1):
        path = Path(item["path"]).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Overlay asset not found: {path}")
        start = float(item["start"])
        end = float(item["end"])
        max_w = int(item.get("max_width", 880))
        max_h = int(item.get("max_height", 760))
        pos_y = int(item.get("y", 420))
        if is_image_path(path):
            cmd += ["-i", str(path)]
            prep = f"[{idx}:v]scale={max_w}:{max_h}:force_original_aspect_ratio=decrease[ov{idx}]"
            eof = "repeat"
        else:
            cmd += ["-i", str(path)]
            prep = (
                f"[{idx}:v]setpts=PTS-STARTPTS+{start:.3f}/TB,"
                f"scale={max_w}:{max_h}:force_original_aspect_ratio=decrease[ov{idx}]"
            )
            eof = "pass"
        filter_lines.append(prep)
        next_label = f"[vov{idx}]"
        filter_lines.append(
            f"{current_label}[ov{idx}]overlay=(W-w)/2:{pos_y}:eof_action={eof}:"
            f"enable='between(t,{start:.3f},{end:.3f})'{next_label}"
        )
        current_label = next_label

    filter_lines.append(f"{current_label}format=yuv420p[vout]")
    cmd += [
        "-filter_complex",
        ";".join(filter_lines),
        "-map",
        "[vout]",
        "-map",
        "0:a?",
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
        str(out_video),
    ]
    subprocess.run(cmd, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Prepare or composite user-supplied image/video overlays."
    )
    parser.add_argument("--edl", type=Path, required=True, help="Path to edl.json.")
    parser.add_argument("--in", dest="in_video", type=Path, default=None, help="Input video.")
    parser.add_argument("--out", type=Path, default=None, help="Output video.")
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="Pipeline mode: write overlays_spec.json in work_dir.",
    )
    parser.add_argument(
        "--overlay",
        action="append",
        default=[],
        help="Additional overlay formatted as PATH@START:END (repeatable).",
    )
    args = parser.parse_args(argv)

    edl = read_json(args.edl)
    try:
        extra = [parse_overlay_arg(spec) for spec in args.overlay]

        if args.work_dir is not None:
            work_dir = args.work_dir.expanduser().resolve()
            spec = prepare_overlays_spec(edl, work_dir, extra_overlays=extra)
            print(
                f"Prepared overlays spec ({spec['count']} overlays) -> "
                f"{work_dir / 'overlays_spec.json'}"
            )
            return 0

        if args.in_video is None or args.out is None:
            parser.error("Provide either --work-dir DIR or both --in VIDEO and --out VIDEO.")

        run_standalone_overlays(
            edl,
            args.in_video.expanduser().resolve(),
            args.out.expanduser().resolve(),
            extra_overlays=extra,
        )
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    print(f"Wrote video with overlays -> {args.out.expanduser().resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
