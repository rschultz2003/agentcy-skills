#!/usr/bin/env python3
"""Single-encode compositor combining cuts, 9:16 reframe, zooms, overlays, title, and captions."""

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
from captions import prepare_captions_spec  # noqa: E402
from cut import build_cut_filter_lines, prepare_cut_spec  # noqa: E402
from overlays import prepare_overlays_spec  # noqa: E402
from reframe import prepare_reframe_spec  # noqa: E402
from title import prepare_title_spec  # noqa: E402


def _load_fresh_spec(spec_path: Path, expected_hash: str) -> dict[str, Any] | None:
    """Return existing spec JSON only if it was generated for the exact current EDL."""
    if not spec_path.is_file():
        return None
    spec = read_json(spec_path)
    if spec.get("edl_hash") != expected_hash:
        return None
    return spec


def _ensure_specs(
    edl: dict[str, Any],
    work_dir: Path,
    font_path: str | None = None,
) -> dict[str, dict[str, Any]]:
    work_dir.mkdir(parents=True, exist_ok=True)
    expected_hash = compute_edl_hash(edl)

    cut_spec = _load_fresh_spec(work_dir / "cut_spec.json", expected_hash)
    if cut_spec is None:
        cut_spec = prepare_cut_spec(edl, work_dir)

    reframe_spec = _load_fresh_spec(work_dir / "reframe_spec.json", expected_hash)
    if reframe_spec is None:
        reframe_spec = prepare_reframe_spec(edl, work_dir)

    title_spec = _load_fresh_spec(work_dir / "title_spec.json", expected_hash)
    if (
        title_spec is None
        or font_path is not None
        or (title_spec.get("enabled") and not Path(str(title_spec.get("png", ""))).is_file())
    ):
        title_spec = prepare_title_spec(edl, work_dir, font_path=font_path)

    captions_spec = _load_fresh_spec(work_dir / "captions_spec.json", expected_hash)
    if (
        captions_spec is None
        or font_path is not None
        or (
            captions_spec.get("enabled")
            and not Path(str(captions_spec.get("ffconcat", ""))).is_file()
        )
    ):
        captions_spec = prepare_captions_spec(edl, work_dir, font_path=font_path)

    overlays_spec = _load_fresh_spec(work_dir / "overlays_spec.json", expected_hash)
    if overlays_spec is None:
        overlays_spec = prepare_overlays_spec(edl, work_dir)

    return {
        "cut": cut_spec,
        "reframe": reframe_spec,
        "title": title_spec,
        "captions": captions_spec,
        "overlays": overlays_spec,
    }


def render_video(
    edl: dict[str, Any],
    work_dir: Path,
    out_path: Path,
    font_path: str | None = None,
) -> dict[str, Any]:
    """Composite all prepared layers in one ffmpeg encode and write render manifests."""
    source = Path(edl["source"]["path"]).expanduser().resolve()
    validate_output_not_source(source, out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    specs = _ensure_specs(edl, work_dir, font_path=font_path)
    cut_spec = specs["cut"]
    reframe_spec = specs["reframe"]
    title_spec = specs["title"]
    captions_spec = specs["captions"]
    overlays_spec = specs["overlays"]

    has_audio = bool(cut_spec.get("has_audio", True))
    fps = float(cut_spec.get("fps", 30.0))
    fps_str = f"{fps:.3f}".rstrip("0").rstrip(".")

    cmd: list[str] = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source)]
    next_input_idx = 1

    filter_lines = build_cut_filter_lines(
        cut_spec["segments"],
        has_audio=has_audio,
        fps=fps,
        input_index=0,
        video_out_label="vcat",
        audio_out_label="acat",
    )

    filter_lines.append(f"[vcat]{reframe_spec['filter']}[vref]")
    current_v = "[vref]"

    zoom_lines = edl.get("zoom_lines", [])
    for z_idx, z_item in enumerate(zoom_lines):
        z_start = float(z_item["start"])
        z_end = float(z_item["end"])
        z_scale = float(z_item.get("scale", 1.12))
        scaled_w = int(round(TARGET_WIDTH * z_scale / 2.0) * 2)
        scaled_h = int(round(TARGET_HEIGHT * z_scale / 2.0) * 2)
        crop_x = (scaled_w - TARGET_WIDTH) // 2
        crop_y = (scaled_h - TARGET_HEIGHT) // 2
        next_v = f"[vzoom{z_idx}]"
        filter_lines.append(f"{current_v}split[zb{z_idx}][zz{z_idx}]")
        filter_lines.append(
            f"[zz{z_idx}]scale={scaled_w}:{scaled_h},"
            f"crop={TARGET_WIDTH}:{TARGET_HEIGHT}:{crop_x}:{crop_y}[zs{z_idx}]"
        )
        filter_lines.append(
            f"[zb{z_idx}][zs{z_idx}]overlay=0:0:"
            f"enable='between(t,{z_start:.3f},{z_end:.3f})'{next_v}"
        )
        current_v = next_v

    for o_idx, ov in enumerate(overlays_spec.get("overlays", [])):
        in_idx = next_input_idx
        next_input_idx += 1
        cmd += ["-i", ov["path"]]
        max_w = int(ov.get("max_width", 880))
        max_h = int(ov.get("max_height", 760))
        pos_y = int(ov.get("y", 420))
        start = float(ov["start"])
        end = float(ov["end"])
        if ov.get("kind") == "image":
            filter_lines.append(
                f"[{in_idx}:v]scale={max_w}:{max_h}:force_original_aspect_ratio=decrease[ov{o_idx}]"
            )
            eof = "repeat"
        else:
            filter_lines.append(
                f"[{in_idx}:v]setpts=PTS-STARTPTS+{start:.3f}/TB,"
                f"scale={max_w}:{max_h}:force_original_aspect_ratio=decrease[ov{o_idx}]"
            )
            eof = "pass"
        next_v = f"[vov{o_idx}]"
        filter_lines.append(
            f"{current_v}[ov{o_idx}]overlay=(W-w)/2:{pos_y}:eof_action={eof}:"
            f"enable='between(t,{start:.3f},{end:.3f})'{next_v}"
        )
        current_v = next_v

    if title_spec.get("enabled") and title_spec.get("png"):
        in_idx = next_input_idx
        next_input_idx += 1
        cmd += ["-i", title_spec["png"]]
        dur = title_spec.get("duration")
        enable_expr = f":enable='between(t,0,{float(dur):.3f})'" if dur is not None else ""
        next_v = "[vtitle]"
        filter_lines.append(
            f"{current_v}[{in_idx}:v]overlay=0:0:eof_action=repeat{enable_expr}{next_v}"
        )
        current_v = next_v

    if captions_spec.get("enabled") and captions_spec.get("ffconcat"):
        in_idx = next_input_idx
        next_input_idx += 1
        cmd += ["-f", "concat", "-safe", "0", "-i", captions_spec["ffconcat"]]
        strip_y = int(captions_spec.get("strip_y", 1320))
        filter_lines.append(f"[{in_idx}:v]fps={fps_str},format=rgba[capstream]")
        next_v = "[vcap]"
        filter_lines.append(
            f"{current_v}[capstream]overlay=0:{strip_y}:eof_action=pass{next_v}"
        )
        current_v = next_v

    filter_lines.append(f"{current_v}format=yuv420p[vout]")

    filter_script_path = work_dir / "filter_complex.txt"
    filter_script_path.write_text(";\n".join(filter_lines) + "\n", encoding="utf-8")

    cmd += [
        "-filter_complex_script",
        str(filter_script_path),
        "-map",
        "[vout]",
    ]
    if has_audio:
        cmd += ["-map", "[acat]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]

    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)

    font_used = title_spec.get("font_used") or captions_spec.get("font_used")
    manifest = {
        "version": 1,
        "output": str(out_path),
        "source": edl["source"],
        "work_dir": str(work_dir),
        "filter_script": str(filter_script_path),
        "font_used": font_used,
        "reframe": reframe_spec,
        "title": title_spec,
        "captions": captions_spec,
        "overlays": overlays_spec,
        "zoom_lines": zoom_lines,
        "hook_move": edl.get("hook_move", {}),
        "stats": edl.get("stats", {}),
    }

    work_manifest = write_json(work_dir / "render_manifest.json", manifest)
    sidecar_manifest = write_json(Path(f"{out_path}.manifest.json"), manifest)
    manifest["manifest_paths"] = [str(sidecar_manifest), str(work_manifest)]
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render final 9:16 video in a single ffmpeg encode from edl.json and work-dir."
    )
    parser.add_argument("--edl", type=Path, required=True, help="Path to edl.json.")
    parser.add_argument(
        "--work-dir",
        type=Path,
        required=True,
        help="Working directory holding layer specs/assets.",
    )
    parser.add_argument("--out", type=Path, required=True, help="Output final video path.")
    parser.add_argument(
        "--font",
        default=None,
        help="Optional font path used when auto-preparing title or caption assets.",
    )
    args = parser.parse_args(argv)

    edl = read_json(args.edl)
    work_dir = args.work_dir.expanduser().resolve()
    out_path = args.out.expanduser().resolve()
    try:
        manifest = render_video(edl, work_dir, out_path, font_path=args.font)
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    print(
        f"Rendered final video -> {out_path}\n"
        f"  Manifest: {manifest['manifest_paths'][0]}\n"
        f"  Title: {'ON' if manifest['title']['enabled'] else 'OFF'} | "
        f"Captions: {'ON' if manifest['captions']['enabled'] else 'OFF'} | "
        f"Overlays: {manifest['overlays']['count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
