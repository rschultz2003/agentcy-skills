#!/usr/bin/env python3
"""Plan a reel edit and emit edl.json before any rendering takes place."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import (  # noqa: E402
    DEFAULT_CAPTION_STYLE,
    DEFAULT_CAPTION_WORDS,
    DEFAULT_MAX_PAUSE,
    DEFAULT_SILENCE_DB,
    build_edl,
    parse_overlay_arg,
    parse_zoom_arg,
    probe_video,
    read_json,
    run_silencedetect,
    validate_output_not_inputs,
    write_json,
)


def _load_silences_json(path: Path) -> list[tuple[float, float]]:
    data = read_json(path)
    items = data.get("silences", data) if isinstance(data, dict) else data
    silences: list[tuple[float, float]] = []
    for item in items:
        if isinstance(item, dict):
            silences.append((float(item["start"]), float(item["end"])))
        else:
            silences.append((float(item[0]), float(item[1])))
    return silences


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate an editable edl.json plan covering cuts, hook move, "
            "title, captions, and overlays."
        )
    )
    parser.add_argument("--video", type=Path, required=True, help="Path to source video.")
    parser.add_argument("--transcript", type=Path, required=True, help="Path to transcript.json.")
    parser.add_argument("--out", type=Path, required=True, help="Output path for edl.json.")
    parser.add_argument(
        "--inspect",
        type=Path,
        default=None,
        help="Optional inspect.json from inspect_clip.py (probes video if omitted).",
    )
    title_group = parser.add_mutually_exclusive_group()
    title_group.add_argument("--title", default=None, help="Fixed title shown from frame 1.")
    title_group.add_argument(
        "--no-title",
        action="store_true",
        help="Disable the frame-1 title overlay.",
    )
    parser.add_argument(
        "--title-duration",
        type=float,
        default=None,
        help="Optional title display duration in seconds (default: full video).",
    )
    parser.add_argument(
        "--hook-line",
        default=None,
        help="Spoken line from the transcript to move to the start of the clip.",
    )
    parser.add_argument(
        "--hook-json",
        type=Path,
        default=None,
        help="Optional hook-writer handoff JSON containing hook_line and title_text.",
    )
    parser.add_argument(
        "--caption-style",
        choices=("plain", "highlight"),
        default=DEFAULT_CAPTION_STYLE,
        help="Caption style: plain (default, 43 of 81) or highlight (21 of 81).",
    )
    parser.add_argument(
        "--caption-words",
        type=int,
        default=DEFAULT_CAPTION_WORDS,
        help="Words per caption chunk (default: 3).",
    )
    parser.add_argument(
        "--no-captions",
        action="store_true",
        help="Disable burned-in captions.",
    )
    parser.add_argument(
        "--overlays",
        nargs="*",
        default=[],
        help="User overlays formatted as PATH@START:END.",
    )
    parser.add_argument(
        "--zoom-lines",
        nargs="*",
        default=[],
        help="Optional punch-in zoom ranges formatted as START:END or START:END:SCALE.",
    )
    parser.add_argument(
        "--max-pause",
        type=float,
        default=DEFAULT_MAX_PAUSE,
        help="Longest internal pause kept in seconds (default: 0.4, not measured).",
    )
    parser.add_argument(
        "--silence-db",
        type=float,
        default=DEFAULT_SILENCE_DB,
        help="ffmpeg silencedetect threshold in dB (default: -40).",
    )
    parser.add_argument(
        "--x-offset",
        type=float,
        default=0.5,
        help="Horizontal crop anchor from 0.0 (left) to 1.0 (right), default 0.5 (center).",
    )
    parser.add_argument(
        "--silences-json",
        type=Path,
        default=None,
        help="Optional precomputed silences JSON (skips ffmpeg silencedetect).",
    )
    args = parser.parse_args(argv)

    video = args.video.expanduser().resolve()
    try:
        overlays = [parse_overlay_arg(spec) for spec in args.overlays]
        zoom_lines = [parse_zoom_arg(spec) for spec in args.zoom_lines]
        validate_output_not_inputs(
            [
                video,
                args.transcript,
                args.inspect,
                args.hook_json,
                args.silences_json,
                *(ov["path"] for ov in overlays),
            ],
            args.out,
        )
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    inspect_meta: dict[str, Any] = (
        read_json(args.inspect) if args.inspect is not None else probe_video(video)
    )
    transcript = read_json(args.transcript)
    words = transcript.get("words", [])

    hook_line = args.hook_line
    title_text = args.title
    if args.hook_json is not None:
        hook_data = read_json(args.hook_json)
        if not hook_line and hook_data.get("hook_line"):
            hook_line = str(hook_data["hook_line"])
        if not args.no_title and not title_text and hook_data.get("title_text"):
            title_text = str(hook_data["title_text"])

    if args.silences_json is not None:
        silences = _load_silences_json(args.silences_json)
    else:
        min_detect = min(0.25, max(0.1, args.max_pause * 0.6))
        silences = run_silencedetect(
            video,
            silence_db=args.silence_db,
            min_duration=min_detect,
            duration=float(inspect_meta["duration"]),
        )

    edl = build_edl(
        source_path=video,
        inspect_meta=inspect_meta,
        words=words,
        silences=silences,
        title_text=title_text,
        title_enabled=not args.no_title,
        title_duration=args.title_duration,
        hook_line=hook_line,
        captions_enabled=not args.no_captions,
        caption_style=args.caption_style,
        caption_words=args.caption_words,
        overlays=overlays,
        zoom_lines=zoom_lines,
        max_pause=args.max_pause,
        silence_db=args.silence_db,
        x_offset=args.x_offset,
    )

    out_path = write_json(args.out, edl)
    stats = edl["stats"]
    cap_label = (
        f"ON ({edl['captions']['style']})" if edl["captions"]["enabled"] else "OFF"
    )
    print(
        f"Planned EDL -> {out_path}\n"
        f"  Segments: {stats['segment_count']} | "
        f"Duration: {stats['output_duration']:.2f}s (from {stats['source_duration']:.2f}s, "
        f"removed {stats['time_removed']:.2f}s)\n"
        f"  Title: {'ON' if edl['title']['enabled'] else 'OFF'} | "
        f"Captions: {cap_label} | "
        f"Overlays: {len(edl['overlays'])} | "
        f"Hook move: {'APPLIED' if edl['hook_move']['applied'] else 'OFF'}"
    )
    for warning in edl["warnings"]:
        print(f"  WARNING: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
