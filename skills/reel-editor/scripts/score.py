#!/usr/bin/env python3
"""Inspect an output (or raw) video and print the baseline edit scorecard."""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _lib import (  # noqa: E402
    DEFAULT_MAX_PAUSE,
    DEFAULT_SILENCE_DB,
    format_scorecard,
    probe_video,
    read_json,
    run_silencedetect,
)


def _extract_frame_rgb(video_path: Path, timestamp: float | None) -> Any:
    """Decode one video frame into a Pillow RGB image; timestamp=None decodes frame 1 directly."""
    from PIL import Image

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if timestamp is not None and float(timestamp) > 0.0:
        cmd.extend(["-ss", f"{float(timestamp):.3f}"])
    cmd.extend(
        [
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-",
        ]
    )
    proc = subprocess.run(cmd, capture_output=True, check=True)
    return Image.open(io.BytesIO(proc.stdout)).convert("RGB")


def _luma(rgb: tuple[int, int, int]) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _verify_overlay_in_frame(
    frame_rgb: Any,
    overlay_png: Path,
    y_offset: int = 0,
) -> tuple[bool, dict[str, Any]]:
    """Verify whether an RGBA overlay PNG is visibly burned into frame_rgb."""
    from PIL import Image

    if not overlay_png.is_file():
        return False, {"reason": f"overlay PNG missing: {overlay_png}"}

    ov = Image.open(overlay_png).convert("RGBA")
    fw, fh = frame_rgb.size
    ow, oh = ov.size
    ov_px = ov.load()
    fr_px = frame_rgb.load()

    bright_coords: list[tuple[int, int, tuple[int, int, int]]] = []
    dark_coords: list[tuple[int, int]] = []

    step = 2
    for y in range(0, oh, step):
        fy = y + y_offset
        if fy < 0 or fy >= fh:
            continue
        for x in range(0, min(ow, fw), step):
            r, g, b, a = ov_px[x, y]
            if a >= 240:
                lum = _luma((r, g, b))
                if lum >= 185.0:
                    bright_coords.append((x, fy, (r, g, b)))
            if a >= 200:
                lum = _luma((r, g, b))
                if lum <= 65.0:
                    dark_coords.append((x, fy))

    if not bright_coords:
        return False, {"reason": "no opaque bright text pixels in overlay PNG"}

    stride_b = max(1, len(bright_coords) // 1500)
    sampled_b = bright_coords[::stride_b]
    b_luma_sum = 0.0
    b_mae_sum = 0.0
    for x, fy, target_rgb in sampled_b:
        actual = fr_px[x, fy]
        b_luma_sum += _luma(actual)
        b_mae_sum += (
            abs(actual[0] - target_rgb[0])
            + abs(actual[1] - target_rgb[1])
            + abs(actual[2] - target_rgb[2])
        ) / 3.0
    text_luma = b_luma_sum / len(sampled_b)
    text_mae = b_mae_sum / len(sampled_b)

    if dark_coords:
        stride_d = max(1, len(dark_coords) // 1500)
        sampled_d = dark_coords[::stride_d]
        d_luma_sum = sum(_luma(fr_px[x, fy]) for x, fy in sampled_d)
        pill_luma = d_luma_sum / len(sampled_d)
        contrast = text_luma - pill_luma
        passed = (
            text_luma >= 160.0
            and text_mae <= 70.0
            and pill_luma <= 95.0
            and contrast >= 80.0
        )
        return passed, {
            "text_luma": round(text_luma, 1),
            "text_mae": round(text_mae, 1),
            "pill_luma": round(pill_luma, 1),
            "contrast": round(contrast, 1),
        }

    passed = text_luma >= 165.0 and text_mae <= 60.0
    return passed, {
        "text_luma": round(text_luma, 1),
        "text_mae": round(text_mae, 1),
    }


def _discover_manifest(
    video_path: Path,
    manifest_arg: Path | None,
    work_dir_arg: Path | None,
) -> Path | None:
    if manifest_arg is not None:
        resolved = manifest_arg.expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"Manifest not found: {resolved}")
        return resolved

    sidecar = Path(f"{video_path}.manifest.json")
    if sidecar.is_file():
        return sidecar

    if work_dir_arg is not None:
        candidate = work_dir_arg.expanduser().resolve() / "render_manifest.json"
        if candidate.is_file():
            return candidate

    return None


def _select_evenly(items: list[Any], limit: int) -> list[Any]:
    if len(items) <= limit:
        return items
    if limit == 1:
        return [items[len(items) // 2]]
    indices = [round(i * (len(items) - 1) / (limit - 1)) for i in range(limit)]
    return [items[i] for i in indices]


def _verify_title(
    video_path: Path,
    duration: float,
    manifest: dict[str, Any],
) -> tuple[str, bool]:
    title_spec = manifest.get("title", {})
    if not title_spec.get("enabled"):
        return "ABSENT", False
    png_str = title_spec.get("png")
    if not png_str:
        return "ABSENT (missing title asset)", False

    frame = _extract_frame_rgb(video_path, None)
    passed, _ = _verify_overlay_in_frame(frame, Path(png_str), y_offset=0)
    if passed:
        return "PRESENT (verified on frame 1)", True
    return "ABSENT (pixel check failed on frame 1)", False


def _adjacent_cue_pngs(gap: dict[str, float], cues: list[dict[str, Any]]) -> list[Path]:
    """Return PNG paths of cues overlapping or immediately adjacent to a caption gap."""
    gap_start = float(gap["start"])
    gap_end = float(gap["end"])
    prev_cue: dict[str, Any] | None = None
    next_cue: dict[str, Any] | None = None
    overlapping: list[dict[str, Any]] = []
    for cue in cues:
        c_end = float(cue["end"])
        c_start = float(cue["start"])
        if c_end <= gap_start + 0.05:
            prev_cue = cue
        elif c_start >= gap_end - 0.05 and next_cue is None:
            next_cue = cue
        elif c_start < gap_end and c_end > gap_start:
            overlapping.append(cue)
    pngs: list[Path] = []
    for candidate in (*overlapping, prev_cue, next_cue):
        if candidate is not None and candidate.get("png"):
            p = Path(candidate["png"])
            if p not in pngs:
                pngs.append(p)
    if not pngs and cues and cues[0].get("png"):
        pngs.append(Path(cues[0]["png"]))
    return pngs


def _verify_captions(
    video_path: Path,
    duration: float,
    manifest: dict[str, Any],
) -> tuple[str, bool, dict[str, Any]]:
    cap_spec = manifest.get("captions", {})
    if not cap_spec.get("enabled"):
        return "ABSENT", False, {"cues_checked": 0, "gaps_checked": 0}

    cues = list(cap_spec.get("cues", []))
    if not cues:
        return "ABSENT (no cues)", False, {"cues_checked": 0, "gaps_checked": 0}

    strip_y = int(cap_spec.get("strip_y", 1320))
    eligible_cues = [c for c in cues if (float(c["end"]) - float(c["start"])) >= 0.12]
    chosen_cues = _select_evenly(eligible_cues or cues, 3)

    cue_passes = 0
    first_cue_png: Path | None = None
    for cue in chosen_cues:
        mid = (float(cue["start"]) + float(cue["end"])) / 2.0
        mid = min(max(0.0, mid), max(0.0, duration - 0.04))
        cue_png = Path(cue["png"])
        if first_cue_png is None:
            first_cue_png = cue_png
        frame = _extract_frame_rgb(video_path, mid)
        passed, _ = _verify_overlay_in_frame(frame, cue_png, y_offset=strip_y)
        if passed:
            cue_passes += 1

    gaps = list(cap_spec.get("gaps", []))
    eligible_gaps = [g for g in gaps if (float(g["end"]) - float(g["start"])) >= 0.14]
    chosen_gaps = _select_evenly(eligible_gaps, 2)
    gaps_clear = 0
    for gap in chosen_gaps:
        mid = (float(gap["start"]) + float(gap["end"])) / 2.0
        mid = min(max(0.04, mid), max(0.04, duration - 0.04))
        frame = _extract_frame_rgb(video_path, mid)
        adjacent = _adjacent_cue_pngs(gap, cues)
        if not any(_verify_overlay_in_frame(frame, png, y_offset=strip_y)[0] for png in adjacent):
            gaps_clear += 1

    all_cues_ok = cue_passes == len(chosen_cues) and len(chosen_cues) > 0
    all_gaps_ok = gaps_clear == len(chosen_gaps)
    details = {
        "cues_checked": len(chosen_cues),
        "cues_passed": cue_passes,
        "gaps_checked": len(chosen_gaps),
        "gaps_clear": gaps_clear,
    }
    if all_cues_ok and all_gaps_ok:
        return (
            f"PRESENT (verified {cue_passes}/{len(chosen_cues)} cues, "
            f"{gaps_clear}/{len(chosen_gaps)} gaps clear)",
            True,
            details,
        )
    return (
        f"ABSENT (pixel check failed: {cue_passes}/{len(chosen_cues)} cues, "
        f"{gaps_clear}/{len(chosen_gaps)} gaps clear)",
        False,
        details,
    )


def score_video(
    video_path: Path,
    manifest_path: Path | None = None,
    source_path: Path | None = None,
    silence_db: float = DEFAULT_SILENCE_DB,
) -> dict[str, Any]:
    """Inspect a video and return structured scorecard metrics."""
    meta = probe_video(video_path)
    duration = float(meta["duration"])
    width = int(meta["width"])
    height = int(meta["height"])
    ratio = (width / height) if height > 0 else 0.0
    is_vertical_9_16 = height > width and abs(ratio - (9.0 / 16.0)) <= 0.02

    silences = (
        run_silencedetect(video_path, silence_db=silence_db, min_duration=0.20, duration=duration)
        if meta["has_audio"]
        else []
    )
    silence_seconds = round(sum(b - a for a, b in silences), 3)
    silence_share_pct = round((silence_seconds / duration * 100.0) if duration > 0 else 0.0, 2)
    longest_pause_s = round(max((b - a for a, b in silences), default=0.0), 3)
    pauses_over = sum(1 for a, b in silences if (b - a) > DEFAULT_MAX_PAUSE)

    metrics: dict[str, Any] = {
        "video": str(video_path),
        "width": width,
        "height": height,
        "orientation": meta["orientation"],
        "is_vertical_9_16": is_vertical_9_16,
        "has_audio": bool(meta["has_audio"]),
        "duration": round(duration, 3),
        "silence_seconds": silence_seconds,
        "silence_share_pct": silence_share_pct,
        "longest_pause_s": longest_pause_s,
        "pauses_over_0_4s": pauses_over,
        "manifest_used": str(manifest_path) if manifest_path else None,
        "title_present": None,
        "title_status": "not verified (no render manifest)",
        "captions_present": None,
        "captions_status": "not verified (no render manifest)",
        "caption_style": None,
        "overlays_present": None,
        "overlays_status": "not verified (no render manifest)",
        "font_used": None,
    }

    if source_path is not None:
        src_resolved = source_path.expanduser().resolve()
        src_meta = probe_video(src_resolved)
        src_dur = float(src_meta["duration"])
        src_sil = (
            run_silencedetect(
                src_resolved,
                silence_db=silence_db,
                min_duration=0.20,
                duration=src_dur,
            )
            if src_meta["has_audio"]
            else []
        )
        src_sil_s = round(sum(b - a for a, b in src_sil), 3)
        src_share = round((src_sil_s / src_dur * 100.0) if src_dur > 0 else 0.0, 2)
        metrics["source"] = str(src_resolved)
        metrics["source_duration"] = round(src_dur, 3)
        metrics["source_silence_seconds"] = src_sil_s
        metrics["source_silence_share_pct"] = src_share

    if manifest_path is not None:
        manifest = read_json(manifest_path)
        title_status, title_ok = _verify_title(video_path, duration, manifest)
        cap_status, cap_ok, cap_details = _verify_captions(video_path, duration, manifest)
        ov_count = int(manifest.get("overlays", {}).get("count", 0))
        metrics["title_status"] = title_status
        metrics["title_present"] = title_ok
        metrics["captions_status"] = cap_status
        metrics["captions_present"] = cap_ok
        metrics["caption_verification"] = cap_details
        metrics["caption_style"] = (
            manifest.get("captions", {}).get("style")
            if manifest.get("captions", {}).get("enabled")
            else None
        )
        metrics["overlays_present"] = ov_count > 0
        metrics["overlays_status"] = (
            f"PRESENT ({ov_count} user overlays)" if ov_count > 0 else "ABSENT (none supplied)"
        )
        metrics["font_used"] = manifest.get("font_used")

    return metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect a rendered (or raw) video and print the baseline edit scorecard."
    )
    parser.add_argument("video", type=Path, help="Path to video file to score.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional render_manifest.json (auto-discovered at <video>.manifest.json if present).",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="Optional work directory to search for render_manifest.json.",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Optional source video to compute before/after silence reduction.",
    )
    parser.add_argument(
        "--silence-db",
        type=float,
        default=DEFAULT_SILENCE_DB,
        help="Silence detection threshold in dB (default: -40).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print structured metrics as JSON instead of formatted scorecard text.",
    )
    args = parser.parse_args(argv)

    video = args.video.expanduser().resolve()
    manifest_path = _discover_manifest(video, args.manifest, args.work_dir)
    metrics = score_video(
        video,
        manifest_path=manifest_path,
        source_path=args.source,
        silence_db=args.silence_db,
    )

    if args.json:
        print(json.dumps(metrics, indent=2))
    else:
        print(format_scorecard(metrics))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
