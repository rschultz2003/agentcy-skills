#!/usr/bin/env python3
"""Render caption strip RGBA PNGs and ffconcat manifest using Pillow."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import (  # noqa: E402
    CAPTION_STRIP_HEIGHT,
    CAPTION_STRIP_Y,
    DEFAULT_FPS,
    TARGET_WIDTH,
    read_json,
    resolve_font,
    validate_output_not_source,
    write_json,
)

WHITE_FILL = (255, 255, 255, 255)
HIGHLIGHT_FILL = (250, 204, 21, 255)
PILL_FILL = (15, 23, 42, 232)


def _ffconcat_escape(path: Path) -> str:
    return str(path.resolve()).replace("'", "'\\''")


def render_caption_cue_png(
    cue: dict[str, Any],
    out_png: Path,
    font_path: str | None = None,
    strip_width: int = TARGET_WIDTH,
    strip_height: int = CAPTION_STRIP_HEIGHT,
) -> dict[str, Any]:
    """Render one caption cue onto a compact transparent RGBA strip."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (strip_width, strip_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    words = [str(w) for w in (cue.get("words") or str(cue.get("text", "")).split())]
    full_text = " ".join(words).strip()
    active_index = cue.get("active_index")

    max_width = int(strip_width * 0.86)
    chosen_font = None
    chosen_label = ""
    text_bbox = (0, 0, 0, 0)
    for size in (64, 56, 48, 42, 36):
        font_obj, label = resolve_font(font_path=font_path, size=size)
        bbox = draw.textbbox((0, 0), full_text, font=font_obj)
        chosen_font = font_obj
        chosen_label = label
        text_bbox = bbox
        if (bbox[2] - bbox[0]) <= max_width:
            break

    text_w = text_bbox[2] - text_bbox[0]
    text_h = text_bbox[3] - text_bbox[1]
    pad_x = 34
    pad_y = 22
    pill_w = min(strip_width - 40, text_w + pad_x * 2)
    pill_h = min(strip_height - 20, text_h + pad_y * 2)
    pill_x0 = (strip_width - pill_w) // 2
    pill_y0 = (strip_height - pill_h) // 2
    pill_x1 = pill_x0 + pill_w
    pill_y1 = pill_y0 + pill_h

    draw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x1, pill_y1],
        radius=22,
        fill=PILL_FILL,
    )

    base_x = (strip_width - text_w) // 2 - text_bbox[0]
    base_y = (strip_height - text_h) // 2 - text_bbox[1]

    if active_index is None or not words:
        draw.text((base_x, base_y), full_text, font=chosen_font, fill=WHITE_FILL)
    else:
        space_w = draw.textlength(" ", font=chosen_font)
        word_widths = [draw.textlength(w, font=chosen_font) for w in words]
        total_w = sum(word_widths) + space_w * max(0, len(words) - 1)
        cursor_x = (strip_width - total_w) / 2.0
        for idx, word in enumerate(words):
            color = HIGHLIGHT_FILL if idx == active_index else WHITE_FILL
            draw.text((cursor_x, base_y), word, font=chosen_font, fill=color)
            cursor_x += word_widths[idx] + space_w

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return {
        "png": str(out_png),
        "bbox": [pill_x0, pill_y0, pill_x1, pill_y1],
        "font_used": chosen_label,
    }


def prepare_captions_spec(
    edl: dict[str, Any],
    work_dir: Path,
    font_path: str | None = None,
) -> dict[str, Any]:
    """Render caption strip PNGs, blank.png, captions.ffconcat, and captions_spec.json."""
    from PIL import Image

    cap_cfg = edl.get("captions", {})
    enabled = bool(cap_cfg.get("enabled", True))
    cues = list(cap_cfg.get("cues", []))
    style = str(cap_cfg.get("style", "plain"))
    output_duration = float(
        edl.get("stats", {}).get("output_duration")
        or sum(float(s["end"]) - float(s["start"]) for s in edl.get("segments", []))
    )

    if not enabled or not cues:
        spec = {
            "enabled": False,
            "style": style,
            "strip_y": CAPTION_STRIP_Y,
            "strip_height": CAPTION_STRIP_HEIGHT,
            "ffconcat": None,
            "blank_png": None,
            "font_used": None,
            "cues": [],
            "gaps": [],
        }
        write_json(work_dir / "captions_spec.json", spec)
        return spec

    frames_dir = work_dir / "caption_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    blank_png = frames_dir / "blank.png"
    Image.new("RGBA", (TARGET_WIDTH, CAPTION_STRIP_HEIGHT), (0, 0, 0, 0)).save(blank_png)

    ffconcat_lines = ["ffconcat version 1.0"]
    cursor = 0.0
    last_file = blank_png
    font_used: str | None = None
    cue_records: list[dict[str, Any]] = []
    gaps: list[dict[str, float]] = []

    for idx, cue in enumerate(cues):
        start = max(cursor, float(cue["start"]))
        end = float(cue["end"])
        if end <= start + 0.01:
            continue

        if start - cursor >= 0.01:
            gap_dur = start - cursor
            ffconcat_lines.append(f"file '{_ffconcat_escape(blank_png)}'")
            ffconcat_lines.append(f"duration {gap_dur:.6f}")
            last_file = blank_png
            if gap_dur >= 0.12:
                gaps.append({"start": round(cursor, 3), "end": round(start, 3)})

        cue_png = frames_dir / f"cue_{idx:04d}.png"
        rendered = render_caption_cue_png(cue, cue_png, font_path=font_path)
        font_used = font_used or rendered["font_used"]

        cue_dur = end - start
        ffconcat_lines.append(f"file '{_ffconcat_escape(cue_png)}'")
        ffconcat_lines.append(f"duration {cue_dur:.6f}")
        last_file = cue_png

        cue_records.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "text": str(cue.get("text", "")),
                "active_index": cue.get("active_index"),
                "png": rendered["png"],
                "bbox": rendered["bbox"],
            }
        )
        cursor = end

    if output_duration > cursor + 0.01:
        tail_dur = output_duration - cursor
        ffconcat_lines.append(f"file '{_ffconcat_escape(blank_png)}'")
        ffconcat_lines.append(f"duration {tail_dur:.6f}")
        last_file = blank_png
        if tail_dur >= 0.12:
            gaps.append({"start": round(cursor, 3), "end": round(output_duration, 3)})

    # ffmpeg concat demuxer requires repeating the final file line so the last duration applies.
    ffconcat_lines.append(f"file '{_ffconcat_escape(last_file)}'")

    ffconcat_path = work_dir / "captions.ffconcat"
    ffconcat_path.write_text("\n".join(ffconcat_lines) + "\n", encoding="utf-8")

    spec = {
        "enabled": True,
        "style": style,
        "words_per_chunk": int(cap_cfg.get("words_per_chunk", 3)),
        "strip_y": CAPTION_STRIP_Y,
        "strip_height": CAPTION_STRIP_HEIGHT,
        "ffconcat": str(ffconcat_path),
        "blank_png": str(blank_png),
        "font_used": font_used,
        "cues": cue_records,
        "gaps": gaps,
    }
    write_json(work_dir / "captions_spec.json", spec)
    return spec


def run_standalone_captions(
    edl: dict[str, Any],
    in_video: Path,
    out_video: Path,
    font_path: str | None = None,
) -> None:
    validate_output_not_source(in_video, out_video)
    if edl.get("source", {}).get("path"):
        validate_output_not_source(edl["source"]["path"], out_video)
    out_video.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        spec = prepare_captions_spec(edl, Path(tmp), font_path=font_path)
        if not spec["enabled"] or not spec["ffconcat"]:
            shutil.copy2(in_video, out_video)
            return
        fps = float(edl.get("source", {}).get("fps") or DEFAULT_FPS)
        fps_str = f"{round(min(max(fps, 24.0), 60.0), 3):.3f}".rstrip("0").rstrip(".")
        fc = (
            f"[1:v]fps={fps_str},format=rgba[cap];"
            f"[0:v][cap]overlay=0:{spec['strip_y']}:eof_action=pass,format=yuv420p[vout]"
        )
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(in_video),
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            spec["ffconcat"],
            "-filter_complex",
            fc,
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
        description="Render caption strip PNGs + ffconcat manifest (or burn directly into a video)."
    )
    parser.add_argument("--edl", type=Path, required=True, help="Path to edl.json.")
    parser.add_argument("--in", dest="in_video", type=Path, default=None, help="Input video.")
    parser.add_argument("--out", type=Path, default=None, help="Output video.")
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="Pipeline mode: write caption strip PNGs, captions.ffconcat, and captions_spec.json.",
    )
    parser.add_argument("--font", default=None, help="Optional TTF/TTC/OTF font file path.")
    args = parser.parse_args(argv)

    edl = read_json(args.edl)
    if args.work_dir is not None:
        work_dir = args.work_dir.expanduser().resolve()
        spec = prepare_captions_spec(edl, work_dir, font_path=args.font)
        state = f"ON ({len(spec['cues'])} cues, {spec['style']})" if spec["enabled"] else "OFF"
        print(f"Prepared captions spec [{state}] -> {work_dir / 'captions_spec.json'}")
        return 0

    if args.in_video is None or args.out is None:
        parser.error("Provide either --work-dir DIR or both --in VIDEO and --out VIDEO.")

    run_standalone_captions(
        edl,
        args.in_video.expanduser().resolve(),
        args.out.expanduser().resolve(),
        font_path=args.font,
    )
    print(f"Wrote captioned video -> {args.out.expanduser().resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
