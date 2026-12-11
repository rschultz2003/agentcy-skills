#!/usr/bin/env python3
"""Cut and concatenate kept speech segments from edl.json with A/V sync."""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import (  # noqa: E402
    DEFAULT_FPS,
    compute_edl_hash,
    read_json,
    validate_output_not_source,
    write_json,
)


def build_cut_filter_lines(
    segments: list[dict[str, Any]],
    has_audio: bool,
    fps: float = DEFAULT_FPS,
    input_index: int = 0,
    video_out_label: str = "vcat",
    audio_out_label: str = "acat",
) -> list[str]:
    """Build ffmpeg filter_complex lines that trim, fade, and concat segments."""
    if not segments:
        raise ValueError("EDL contains no segments to cut.")

    n = len(segments)
    fps_val = f"{fps:.3f}".rstrip("0").rstrip(".")
    lines: list[str] = []

    if n > 1:
        v_splits = "".join(f"[sv{i}]" for i in range(n))
        lines.append(f"[{input_index}:v]split={n}{v_splits}")
        if has_audio:
            a_splits = "".join(f"[sa{i}]" for i in range(n))
            lines.append(f"[{input_index}:a]asplit={n}{a_splits}")

    concat_inputs: list[str] = []
    for i, seg in enumerate(segments):
        s = float(seg["start"])
        e = float(seg["end"])
        dur = max(0.01, e - s)
        v_in = f"[sv{i}]" if n > 1 else f"[{input_index}:v]"
        lines.append(f"{v_in}trim=start={s:.6f}:end={e:.6f},setpts=PTS-STARTPTS,fps={fps_val}[v{i}]")
        concat_inputs.append(f"[v{i}]")
        if has_audio:
            a_in = f"[sa{i}]" if n > 1 else f"[{input_index}:a]"
            fade = min(0.012, dur / 4.0)
            fade_out_start = max(0.0, dur - fade)
            lines.append(
                f"{a_in}atrim=start={s:.6f}:end={e:.6f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={fade:.4f},"
                f"afade=t=out:st={fade_out_start:.4f}:d={fade:.4f}[a{i}]"
            )
            concat_inputs.append(f"[a{i}]")

    if n == 1:
        lines.append(f"[v0]null[{video_out_label}]")
        if has_audio:
            lines.append(f"[a0]anull[{audio_out_label}]")
    else:
        a_flag = 1 if has_audio else 0
        out_pads = (
            f"[{video_out_label}][{audio_out_label}]" if has_audio else f"[{video_out_label}]"
        )
        lines.append(f"{''.join(concat_inputs)}concat=n={n}:v=1:a={a_flag}{out_pads}")

    return lines


def prepare_cut_spec(edl: dict[str, Any], work_dir: Path) -> dict[str, Any]:
    """Write cut_spec.json in work_dir for single-encode render.py."""
    fps = float(edl.get("source", {}).get("fps") or DEFAULT_FPS)
    norm_fps = DEFAULT_FPS if fps <= 0 else round(min(max(fps, 24.0), 60.0), 3)
    spec = {
        "edl_hash": compute_edl_hash(edl),
        "source": edl["source"]["path"],
        "has_audio": bool(edl["source"].get("has_audio", True)),
        "fps": norm_fps,
        "segments": edl["segments"],
    }
    write_json(work_dir / "cut_spec.json", spec)
    return spec


def run_standalone_cut(edl: dict[str, Any], out_path: Path) -> None:
    source = Path(edl["source"]["path"]).expanduser().resolve()
    validate_output_not_source(source, out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    has_audio = bool(edl["source"].get("has_audio", True))
    fps = float(edl.get("source", {}).get("fps") or DEFAULT_FPS)
    norm_fps = DEFAULT_FPS if fps <= 0 else round(min(max(fps, 24.0), 60.0), 3)
    filter_lines = build_cut_filter_lines(
        edl["segments"],
        has_audio=has_audio,
        fps=norm_fps,
    )
    filter_script = ";\n".join(filter_lines) + "\n"

    with tempfile.TemporaryDirectory() as tmp:
        script_file = Path(tmp) / "cut_filter.txt"
        script_file.write_text(filter_script, encoding="utf-8")
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-filter_complex_script",
            str(script_file),
            "-map",
            "[vcat]",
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Execute cuts and hook move from edl.json (standalone or pipeline spec mode)."
    )
    parser.add_argument("--edl", type=Path, required=True, help="Path to edl.json.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="Standalone mode: write cut video to this path.")
    mode.add_argument(
        "--work-dir",
        type=Path,
        help="Pipeline mode: write cut_spec.json for single-encode render.py.",
    )
    args = parser.parse_args(argv)

    edl = read_json(args.edl)
    if args.work_dir is not None:
        work_dir = args.work_dir.expanduser().resolve()
        spec = prepare_cut_spec(edl, work_dir)
        print(
            f"Prepared cut spec ({len(spec['segments'])} segments) -> {work_dir / 'cut_spec.json'}"
        )
    else:
        out_path = args.out.expanduser().resolve()
        try:
            run_standalone_cut(edl, out_path)
        except ValueError as exc:
            raise SystemExit(f"ERROR: {exc}") from exc
        print(f"Wrote cut video ({len(edl['segments'])} segments) -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
