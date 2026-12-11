#!/usr/bin/env python3
"""Render a fixed frame-1 on-screen title RGBA PNG using Pillow."""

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
    TARGET_HEIGHT,
    TARGET_WIDTH,
    compute_edl_hash,
    read_json,
    resolve_font,
    validate_output_not_source,
    write_json,
)


def _wrap_lines(draw: Any, text: str, font: Any, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        box = draw.textbbox((0, 0), trial, font=font)
        if (box[2] - box[0]) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def render_title_png(
    text: str,
    out_png: Path,
    font_path: str | None = None,
    canvas_width: int = TARGET_WIDTH,
    canvas_height: int = TARGET_HEIGHT,
) -> dict[str, Any]:
    """Render a high-contrast title pill in the top safe zone of a 1080x1920 RGBA PNG."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (canvas_width, canvas_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    max_text_width = int(canvas_width * 0.80)
    chosen_font = None
    chosen_label = ""
    lines: list[str] = []

    for size in (68, 58, 50, 44):
        font_obj, label = resolve_font(font_path=font_path, size=size)
        wrapped = _wrap_lines(draw, text.strip(), font_obj, max_text_width)
        chosen_font = font_obj
        chosen_label = label
        lines = wrapped
        if len(wrapped) <= 3:
            break

    if not lines:
        lines = [text.strip() or "Title"]

    line_metrics: list[tuple[str, int, int, int, int]] = []
    max_line_w = 0
    total_text_h = 0
    line_gap = 14
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=chosen_font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        line_metrics.append((line, w, h, bbox[0], bbox[1]))
        max_line_w = max(max_line_w, w)
        total_text_h += h
    total_text_h += line_gap * max(0, len(line_metrics) - 1)

    pad_x = 42
    pad_y = 28
    pill_w = min(canvas_width - 80, max_line_w + pad_x * 2)
    pill_h = total_text_h + pad_y * 2
    pill_x0 = (canvas_width - pill_w) // 2
    pill_y0 = 180
    pill_x1 = pill_x0 + pill_w
    pill_y1 = pill_y0 + pill_h

    draw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x1, pill_y1],
        radius=26,
        fill=(15, 23, 42, 238),
    )

    cursor_y = pill_y0 + pad_y
    for line, w, h, off_x, off_y in line_metrics:
        text_x = (canvas_width - w) // 2 - off_x
        text_y = cursor_y - off_y
        draw.text((text_x, text_y), line, font=chosen_font, fill=(255, 255, 255, 255))
        cursor_y += h + line_gap

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return {
        "png": str(out_png),
        "bbox": [pill_x0, pill_y0, pill_x1, pill_y1],
        "font_used": chosen_label,
        "lines": lines,
    }


def prepare_title_spec(
    edl: dict[str, Any],
    work_dir: Path,
    font_path: str | None = None,
    duration_override: float | None = None,
) -> dict[str, Any]:
    """Generate title.png (if enabled) and write title_spec.json in work_dir."""
    title_cfg = edl.get("title", {})
    enabled = bool(title_cfg.get("enabled", True))
    text = str(title_cfg.get("text", "")).strip()
    duration = duration_override if duration_override is not None else title_cfg.get("duration")

    if not enabled or not text:
        spec = {
            "edl_hash": compute_edl_hash(edl),
            "enabled": False,
            "text": "",
            "start": 0.0,
            "duration": None,
            "png": None,
            "bbox": None,
            "font_used": None,
        }
        write_json(work_dir / "title_spec.json", spec)
        return spec

    png_path = work_dir / "title.png"
    rendered = render_title_png(text, png_path, font_path=font_path)
    spec = {
        "edl_hash": compute_edl_hash(edl),
        "enabled": True,
        "text": text,
        "start": float(title_cfg.get("start", 0.0)),
        "duration": float(duration) if duration is not None else None,
        "png": rendered["png"],
        "bbox": rendered["bbox"],
        "font_used": rendered["font_used"],
    }
    write_json(work_dir / "title_spec.json", spec)
    return spec


def run_standalone_title(
    edl: dict[str, Any],
    in_video: Path,
    out_video: Path,
    font_path: str | None = None,
    duration_override: float | None = None,
) -> None:
    validate_output_not_source(in_video, out_video)
    if edl.get("source", {}).get("path"):
        validate_output_not_source(edl["source"]["path"], out_video)
    out_video.parent.mkdir(parents=True, exist_ok=True)

    title_cfg = edl.get("title", {})
    if not title_cfg.get("enabled", True) or not str(title_cfg.get("text", "")).strip():
        shutil.copy2(in_video, out_video)
        return

    tmp_png = out_video.parent / f".{out_video.stem}_title.png"
    try:
        render_title_png(str(title_cfg["text"]), tmp_png, font_path=font_path)
        dur = duration_override if duration_override is not None else title_cfg.get("duration")
        enable_expr = f":enable='between(t,0,{float(dur):.3f})'" if dur is not None else ""
        fc = f"[0:v][1:v]overlay=0:0:eof_action=repeat{enable_expr},format=yuv420p[vout]"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(in_video),
            "-i",
            str(tmp_png),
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
    finally:
        if tmp_png.exists():
            tmp_png.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render frame-1 title PNG (pipeline mode) or burn it into a video (standalone)."
    )
    parser.add_argument("--edl", type=Path, required=True, help="Path to edl.json.")
    parser.add_argument("--in", dest="in_video", type=Path, default=None, help="Input video.")
    parser.add_argument("--out", type=Path, default=None, help="Output video.")
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="Pipeline mode: write title.png and title_spec.json in work_dir.",
    )
    parser.add_argument("--font", default=None, help="Optional TTF/TTC/OTF font file path.")
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Optional title duration in seconds (default: full video).",
    )
    args = parser.parse_args(argv)

    edl = read_json(args.edl)
    if args.work_dir is not None:
        work_dir = args.work_dir.expanduser().resolve()
        spec = prepare_title_spec(
            edl,
            work_dir,
            font_path=args.font,
            duration_override=args.duration,
        )
        state = f"ON ({spec['font_used']})" if spec["enabled"] else "OFF"
        print(f"Prepared title spec [{state}] -> {work_dir / 'title_spec.json'}")
        return 0

    if args.in_video is None or args.out is None:
        parser.error("Provide either --work-dir DIR or both --in VIDEO and --out VIDEO.")

    try:
        run_standalone_title(
            edl,
            args.in_video.expanduser().resolve(),
            args.out.expanduser().resolve(),
            font_path=args.font,
            duration_override=args.duration,
        )
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    print(f"Wrote titled video -> {args.out.expanduser().resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
