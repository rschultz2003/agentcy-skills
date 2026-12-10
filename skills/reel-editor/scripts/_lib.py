"""Shared pure-logic and media helpers for the reel-editor skill.

Kept self-contained inside skills/reel-editor/scripts/ so copying the skill
directory standalone works without external package imports. Third-party
dependencies (Pillow, faster-whisper) are imported lazily inside functions so
pure-logic helpers and unit tests run with the Python standard library only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

EDL_SCHEMA_VERSION = 1
TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
DEFAULT_FPS = 30.0
DEFAULT_SILENCE_DB = -40.0
DEFAULT_MAX_PAUSE = 0.4
DEFAULT_PAD_AFTER = 0.12
DEFAULT_PAD_BEFORE = 0.06
DEFAULT_PAD_LAST = 0.35
DEFAULT_LEAD_IN_MAX = 0.5
DEFAULT_FILLERS: tuple[str, ...] = ("um", "uh", "erm", "hmm", "uhh", "umm")
DEFAULT_CAPTION_WORDS = 3
DEFAULT_CAPTION_STYLE = "plain"
CAPTION_STRIP_HEIGHT = 280
CAPTION_STRIP_Y = 1320
TARGET_DURATION_MIN_S = 45.0
TARGET_DURATION_MAX_S = 90.0

SCORECARD_FOOTER = (
    "This checks the baseline edit that viral small-account videos share. "
    "It does not predict views."
)

DATASET_COUNTS: dict[str, str] = {
    "title": "69 of 81; 25 of 25 small accounts",
    "captions": "64 of 81; 24 of 25 small accounts; plain 43 vs highlight 21",
    "overlays": "57 of 81; 21 of 25 small accounts",
    "length": "median 65s, middle half 45 to 93s; small accounts median 59s, 46 to 76s",
    "pace": "fast pace 6 of 81 (slow 44, medium 31)",
    "zooms": "30 of 81",
}

_SILENCE_TOKEN_RE = re.compile(
    r"silence_(start|end|duration):\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
)
_WORD_TOKEN_RE = re.compile(r"[a-z0-9']+")
_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"})

_SYSTEM_FONT_CANDIDATES: tuple[str, ...] = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/System/Library/Fonts/Supplemental/Helvetica.ttc",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/SFNS.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
)


def snap_to_frame(timestamp: float, fps: float = DEFAULT_FPS) -> float:
    """Snap a timestamp in seconds to the nearest frame boundary."""
    if fps <= 0:
        return round(max(0.0, float(timestamp)), 6)
    snapped = round(max(0.0, float(timestamp)) * fps) / fps
    return round(max(0.0, snapped), 6)


def parse_silencedetect(
    stderr_text: str,
    duration: float | None = None,
) -> list[tuple[float, float]]:
    """Parse ffmpeg silencedetect stderr into sorted (start, end) silence intervals.

    Handles trailing unclosed silence_start lines by closing them at ``duration``
    when provided.
    """
    raw_intervals: list[tuple[float, float]] = []
    current_start: float | None = None

    for line in stderr_text.splitlines():
        matches = dict(_SILENCE_TOKEN_RE.findall(line))
        if not matches:
            continue
        if "start" in matches:
            val = max(0.0, float(matches["start"]))
            current_start = val
        if "end" in matches:
            end_val = max(0.0, float(matches["end"]))
            if current_start is not None:
                start_val = current_start
                current_start = None
            elif "duration" in matches:
                start_val = max(0.0, end_val - float(matches["duration"]))
            else:
                continue
            if duration is not None:
                start_val = min(start_val, float(duration))
                end_val = min(end_val, float(duration))
            if end_val > start_val:
                raw_intervals.append((round(start_val, 6), round(end_val, 6)))

    if current_start is not None and duration is not None:
        end_val = float(duration)
        if end_val > current_start:
            raw_intervals.append((round(current_start, 6), round(end_val, 6)))

    if not raw_intervals:
        return []

    raw_intervals.sort(key=lambda pair: (pair[0], pair[1]))
    merged: list[tuple[float, float]] = [raw_intervals[0]]
    for start_val, end_val in raw_intervals[1:]:
        prev_start, prev_end = merged[-1]
        if start_val <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end_val))
        else:
            merged.append((start_val, end_val))
    return merged


def compute_keep_segments(
    duration: float,
    silences: list[tuple[float, float]],
    max_pause: float = DEFAULT_MAX_PAUSE,
    pad_after: float = DEFAULT_PAD_AFTER,
    pad_before: float = DEFAULT_PAD_BEFORE,
    pad_last: float = DEFAULT_PAD_LAST,
    lead_in_max: float = DEFAULT_LEAD_IN_MAX,
    fps: float = DEFAULT_FPS,
    min_segment: float = 0.15,
) -> list[dict[str, float]]:
    """Compute speech segments to keep after trimming long silences.

    - Leading silence >= lead_in_max is trimmed so time before the first word
      stays under lead_in_max (default 0.5s).
    - Internal pauses <= max_pause (default 0.4s) are preserved untouched.
    - Internal pauses > max_pause are cut with word-tail padding (pad_after and
      pad_before) so soft word endings are never clipped.
    - Trailing silence protects the final word tail with pad_last (default 0.35s).
    - Segment edges are snapped to the frame grid.
    """
    dur = float(duration)
    if dur <= 0:
        return []

    clamped: list[tuple[float, float]] = []
    for raw_a, raw_b in sorted(silences, key=lambda pair: (pair[0], pair[1])):
        a = max(0.0, min(dur, float(raw_a)))
        b = max(0.0, min(dur, float(raw_b)))
        if b > a:
            if clamped and a <= clamped[-1][1]:
                clamped[-1] = (clamped[-1][0], max(clamped[-1][1], b))
            else:
                clamped.append((a, b))

    keep: list[tuple[float, float]] = []
    cur = 0.0

    for a, b in clamped:
        sil_dur = b - a
        is_leading = a <= 0.05 and cur <= 0.05
        is_trailing = b >= dur - 0.15

        if is_leading and is_trailing:
            # Entire clip is silent: keep full clip rather than producing an empty EDL.
            return [{"start": 0.0, "end": snap_to_frame(dur, fps)}]

        if is_leading:
            if b >= lead_in_max:
                safe_lead = min(pad_before, max(0.0, lead_in_max - 0.05))
                cur = max(0.0, b - safe_lead)
            continue

        if is_trailing:
            if sil_dur > pad_last:
                seg_end = min(dur, a + pad_last)
                if seg_end > cur:
                    keep.append((cur, seg_end))
                cur = dur
            break

        if sil_dur <= max_pause:
            continue

        seg_end = min(b, a + pad_after)
        next_start = max(seg_end, b - pad_before)
        if next_start <= seg_end:
            continue
        if seg_end > cur:
            keep.append((cur, seg_end))
        cur = next_start

    if dur > cur:
        keep.append((cur, dur))

    snapped: list[dict[str, float]] = []
    frame_step = (1.0 / fps) if fps > 0 else 0.001
    for start_val, end_val in keep:
        s = min(dur, snap_to_frame(start_val, fps))
        e = min(dur, snap_to_frame(end_val, fps))
        if e - s < min_segment:
            continue
        if snapped and s <= snapped[-1]["end"] + frame_step * 0.5:
            snapped[-1]["end"] = max(snapped[-1]["end"], e)
        else:
            snapped.append({"start": s, "end": e})

    if not snapped:
        return [{"start": 0.0, "end": min(dur, snap_to_frame(dur, fps))}]

    return snapped


def _normalize_word_token(text: str) -> str:
    return re.sub(r"^[^\w']+|[^\w']+$", "", text.strip()).lower()


def remove_filler_spans(
    segments: list[dict[str, Any]],
    words: list[dict[str, Any]],
    fillers: tuple[str, ...] = DEFAULT_FILLERS,
    guard: float = 0.02,
    min_filler_cut: float = 0.06,
    min_segment: float = 0.15,
    fps: float = DEFAULT_FPS,
) -> list[dict[str, Any]]:
    """Split keep segments around standalone filler words without clipping neighbors."""
    if not segments or not words:
        return [dict(seg) for seg in segments]

    filler_set = {f.lower() for f in fillers}
    sorted_words = sorted(
        (w for w in words if w.get("start") is not None and w.get("end") is not None),
        key=lambda w: (float(w["start"]), float(w["end"])),
    )

    cut_spans: list[tuple[float, float]] = []
    for idx, word in enumerate(sorted_words):
        token = _normalize_word_token(str(word.get("text", "")))
        if token not in filler_set:
            continue
        w_start = float(word["start"])
        w_end = float(word["end"])
        if w_end <= w_start:
            continue

        cut_start = w_start
        cut_end = w_end
        if idx > 0:
            prev_end = float(sorted_words[idx - 1]["end"])
            cut_start = max(cut_start, prev_end + guard)
        if idx + 1 < len(sorted_words):
            next_start = float(sorted_words[idx + 1]["start"])
            cut_end = min(cut_end, next_start - guard)

        if cut_end - cut_start >= min_filler_cut:
            cut_spans.append((snap_to_frame(cut_start, fps), snap_to_frame(cut_end, fps)))

    if not cut_spans:
        return [dict(seg) for seg in segments]

    current = [dict(seg) for seg in segments]
    for cut_a, cut_b in cut_spans:
        next_segs: list[dict[str, Any]] = []
        for seg in current:
            s = float(seg["start"])
            e = float(seg["end"])
            if cut_b <= s or cut_a >= e:
                next_segs.append(seg)
                continue
            if cut_a > s and (cut_a - s) >= min_segment:
                left = dict(seg)
                left["start"] = s
                left["end"] = cut_a
                next_segs.append(left)
            if e > cut_b and (e - cut_b) >= min_segment:
                right = dict(seg)
                right["start"] = cut_b
                right["end"] = e
                next_segs.append(right)
        current = next_segs

    return current if current else [dict(seg) for seg in segments]


def find_hook_span(
    words: list[dict[str, Any]],
    hook_line: str | None,
    pad_before: float = 0.04,
    pad_after: float = 0.08,
    min_ratio: float = 0.75,
) -> tuple[float, float] | None:
    """Locate the best matching word span (start, end) for hook_line."""
    if not hook_line or not hook_line.strip() or not words:
        return None

    target_tokens = _WORD_TOKEN_RE.findall(hook_line.lower())
    if not target_tokens:
        return None

    sorted_words = sorted(
        (w for w in words if w.get("start") is not None and w.get("end") is not None),
        key=lambda w: (float(w["start"]), float(w["end"])),
    )
    flat_tokens: list[tuple[str, int]] = []
    for w_idx, word in enumerate(sorted_words):
        for tok in _WORD_TOKEN_RE.findall(str(word.get("text", "")).lower()):
            flat_tokens.append((tok, w_idx))

    if not flat_tokens:
        return None

    n_target = len(target_tokens)
    best_span: tuple[int, int] | None = None
    best_score = 0.0

    # Exact contiguous token match first.
    for i in range(0, len(flat_tokens) - n_target + 1):
        window = [flat_tokens[j][0] for j in range(i, i + n_target)]
        if window == target_tokens:
            best_span = (flat_tokens[i][1], flat_tokens[i + n_target - 1][1])
            best_score = 1.0
            break

    # Fuzzy fallback for minor transcription variance.
    if best_span is None:
        min_win = max(1, n_target - 2)
        max_win = min(len(flat_tokens), n_target + 2)
        for win_len in range(min_win, max_win + 1):
            for i in range(0, len(flat_tokens) - win_len + 1):
                window = [flat_tokens[j][0] for j in range(i, i + win_len)]
                ratio = SequenceMatcher(None, target_tokens, window).ratio()
                if ratio > best_score:
                    best_score = ratio
                    best_span = (flat_tokens[i][1], flat_tokens[i + win_len - 1][1])
        if best_score < min_ratio:
            return None

    if best_span is None:
        return None

    first_idx, last_idx = best_span
    raw_start = float(sorted_words[first_idx]["start"]) - pad_before
    raw_end = float(sorted_words[last_idx]["end"]) + pad_after

    if first_idx > 0:
        prev_end = float(sorted_words[first_idx - 1]["end"])
        raw_start = max(raw_start, (prev_end + float(sorted_words[first_idx]["start"])) / 2.0)
    if last_idx + 1 < len(sorted_words):
        next_start = float(sorted_words[last_idx + 1]["start"])
        raw_end = min(raw_end, (float(sorted_words[last_idx]["end"]) + next_start) / 2.0)

    start_val = max(0.0, raw_start)
    end_val = max(start_val + 0.05, raw_end)
    return (start_val, end_val)


def apply_hook_move(
    segments: list[dict[str, Any]],
    words: list[dict[str, Any]],
    hook_line: str | None,
    pad_before: float = 0.04,
    pad_after: float = 0.08,
    fps: float = DEFAULT_FPS,
    min_segment: float = 0.12,
) -> list[dict[str, Any]]:
    """Move the segment matching hook_line to index 0.

    Returns segments unchanged when hook_line is empty or not found.
    """
    if not segments or not hook_line or not hook_line.strip():
        return [dict(seg) for seg in segments]

    span = find_hook_span(words, hook_line, pad_before=pad_before, pad_after=pad_after)
    if span is None:
        return [dict(seg) for seg in segments]

    hook_start = snap_to_frame(span[0], fps)
    hook_end = snap_to_frame(span[1], fps)

    hook_segs: list[dict[str, Any]] = []
    other_segs: list[dict[str, Any]] = []

    for seg in segments:
        s = float(seg["start"])
        e = float(seg["end"])
        if hook_end <= s or hook_start >= e:
            other_segs.append(dict(seg))
            continue

        if hook_start > s and (hook_start - s) >= min_segment:
            before = dict(seg)
            before["start"] = s
            before["end"] = hook_start
            other_segs.append(before)

        mid_s = max(s, hook_start)
        mid_e = min(e, hook_end)
        if mid_e - mid_s >= min_segment:
            hook_piece = dict(seg)
            hook_piece["start"] = mid_s
            hook_piece["end"] = mid_e
            hook_piece["hook"] = True
            hook_segs.append(hook_piece)

        if e > hook_end and (e - hook_end) >= min_segment:
            after = dict(seg)
            after["start"] = hook_end
            after["end"] = e
            other_segs.append(after)

    if not hook_segs:
        return [dict(seg) for seg in segments]

    return hook_segs + other_segs


def remap_word_timestamps(
    words: list[dict[str, Any]],
    segments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Mathematically map source word timestamps onto the cut output timeline.

    Preserves segment order (including hook moves) and drops words outside kept
    segments. Each word is assigned to the segment containing its midpoint.
    """
    if not words or not segments:
        return []

    valid_words = [
        w
        for w in words
        if w.get("start") is not None
        and w.get("end") is not None
        and str(w.get("text", "")).strip()
    ]

    remapped: list[dict[str, Any]] = []
    out_cursor = 0.0

    for seg in segments:
        seg_start = float(seg["start"])
        seg_end = float(seg["end"])
        seg_dur = seg_end - seg_start
        if seg_dur <= 0:
            continue

        seg_words: list[tuple[float, float, str]] = []
        for w in valid_words:
            w_start = float(w["start"])
            w_end = float(w["end"])
            mid = (w_start + w_end) / 2.0
            if seg_start <= mid <= seg_end:
                seg_words.append((w_start, w_end, str(w["text"]).strip()))

        seg_words.sort(key=lambda item: (item[0], item[1]))
        for w_start, w_end, text in seg_words:
            clamped_s = max(seg_start, min(seg_end, w_start))
            clamped_e = max(clamped_s, min(seg_end, w_end))
            out_s = round(out_cursor + (clamped_s - seg_start), 3)
            out_e = round(out_cursor + (clamped_e - seg_start), 3)
            if out_e <= out_s:
                out_e = round(min(out_cursor + seg_dur, out_s + 0.05), 3)
            if out_e > out_s:
                remapped.append({"text": text, "start": out_s, "end": out_e})

        out_cursor += seg_dur

    return remapped


def chunk_captions(
    words: list[dict[str, Any]],
    words_per_chunk: int = DEFAULT_CAPTION_WORDS,
    style: str = DEFAULT_CAPTION_STYLE,
    max_gap: float = 0.8,
) -> list[dict[str, Any]]:
    """Group remapped words into display caption cues.

    - style="plain": one cue per chunk of up to words_per_chunk words.
    - style="highlight": per-word step cues inside each chunk carrying
      active_index so the renderer highlights the active word.
    """
    if words_per_chunk < 1:
        raise ValueError("words_per_chunk must be >= 1")
    if style not in ("plain", "highlight"):
        raise ValueError(f"Unsupported caption style: {style!r}")

    clean_words = [
        {
            "text": str(w["text"]).strip(),
            "start": float(w["start"]),
            "end": float(w["end"]),
        }
        for w in words
        if str(w.get("text", "")).strip()
        and w.get("start") is not None
        and w.get("end") is not None
    ]
    if not clean_words:
        return []

    chunks: list[list[dict[str, Any]]] = []
    current_chunk: list[dict[str, Any]] = []
    for word in clean_words:
        if current_chunk:
            gap = word["start"] - current_chunk[-1]["end"]
            if len(current_chunk) >= words_per_chunk or gap > max_gap:
                chunks.append(current_chunk)
                current_chunk = []
        current_chunk.append(word)
    if current_chunk:
        chunks.append(current_chunk)

    cues: list[dict[str, Any]] = []
    for chunk in chunks:
        texts = [w["text"] for w in chunk]
        full_text = " ".join(texts)
        if style == "plain":
            cues.append(
                {
                    "start": round(chunk[0]["start"], 3),
                    "end": round(max(chunk[-1]["end"], chunk[0]["start"] + 0.08), 3),
                    "text": full_text,
                    "words": texts,
                    "active_index": None,
                }
            )
        else:
            for idx, word in enumerate(chunk):
                cue_start = word["start"]
                if idx + 1 < len(chunk):
                    cue_end = max(word["end"], chunk[idx + 1]["start"])
                    if chunk[idx + 1]["start"] > cue_start:
                        cue_end = chunk[idx + 1]["start"]
                else:
                    cue_end = word["end"]
                if cue_end <= cue_start:
                    cue_end = cue_start + 0.05
                cues.append(
                    {
                        "start": round(cue_start, 3),
                        "end": round(cue_end, 3),
                        "text": full_text,
                        "words": texts,
                        "active_index": idx,
                    }
                )

    for idx in range(len(cues) - 1):
        nxt_start = cues[idx + 1]["start"]
        if cues[idx]["end"] > nxt_start and nxt_start > cues[idx]["start"]:
            cues[idx]["end"] = nxt_start

    return cues


def build_edl(
    source_path: str | Path,
    inspect_meta: dict[str, Any],
    words: list[dict[str, Any]],
    silences: list[tuple[float, float]],
    *,
    title_text: str | None = None,
    title_enabled: bool = True,
    title_duration: float | None = None,
    hook_line: str | None = None,
    captions_enabled: bool = True,
    caption_style: str = DEFAULT_CAPTION_STYLE,
    caption_words: int = DEFAULT_CAPTION_WORDS,
    overlays: list[dict[str, Any]] | None = None,
    zoom_lines: list[dict[str, Any]] | None = None,
    max_pause: float = DEFAULT_MAX_PAUSE,
    silence_db: float = DEFAULT_SILENCE_DB,
    lead_in_max: float = DEFAULT_LEAD_IN_MAX,
    x_offset: float = 0.5,
    fillers: tuple[str, ...] = DEFAULT_FILLERS,
) -> dict[str, Any]:
    """Build a complete schema-v1 edit decision list (EDL) dictionary."""
    source_duration = float(inspect_meta.get("duration", 0.0))
    fps = float(inspect_meta.get("fps") or DEFAULT_FPS)

    segments = compute_keep_segments(
        duration=source_duration,
        silences=silences,
        max_pause=max_pause,
        lead_in_max=lead_in_max,
        fps=fps,
    )
    segments = remove_filler_spans(segments, words, fillers=fillers, fps=fps)

    hook_requested = bool(hook_line and hook_line.strip())
    before_hook = [dict(s) for s in segments]
    if hook_requested:
        segments = apply_hook_move(segments, words, hook_line, fps=fps)
    hook_applied = hook_requested and (
        any(seg.get("hook") for seg in segments) and segments != before_hook
    )

    remapped_words = remap_word_timestamps(words, segments)
    cues = (
        chunk_captions(remapped_words, words_per_chunk=caption_words, style=caption_style)
        if captions_enabled
        else []
    )

    output_duration = round(sum(float(s["end"]) - float(s["start"]) for s in segments), 3)
    time_removed = round(max(0.0, source_duration - output_duration), 3)

    resolved_title = (title_text or "").strip()
    if title_enabled and not resolved_title:
        # Derive a concise default title from the first few spoken words when not provided.
        first_words = [w["text"] for w in remapped_words[:6]]
        resolved_title = " ".join(first_words).strip() or "Watch this"

    warnings: list[str] = []
    if output_duration < TARGET_DURATION_MIN_S:
        warnings.append(
            f"Output duration ({output_duration:.1f}s) is under the 45 to 90s target range "
            f"(dataset {DATASET_COUNTS['length']}). Not forced."
        )
    elif output_duration > TARGET_DURATION_MAX_S:
        warnings.append(
            f"Output duration ({output_duration:.1f}s) is over the 45 to 90s target range "
            f"(dataset {DATASET_COUNTS['length']}). Not forced."
        )
    if hook_requested and not hook_applied:
        warnings.append(
            f"Hook line {hook_line!r} was not moved (not matched or already at the start)."
        )

    return {
        "version": EDL_SCHEMA_VERSION,
        "source": {
            "path": str(source_path),
            "duration": round(source_duration, 3),
            "width": int(inspect_meta.get("width", TARGET_WIDTH)),
            "height": int(inspect_meta.get("height", TARGET_HEIGHT)),
            "fps": round(fps, 3),
            "orientation": str(inspect_meta.get("orientation", "unknown")),
            "rotation": int(inspect_meta.get("rotation", 0)),
            "has_audio": bool(inspect_meta.get("has_audio", True)),
        },
        "settings": {
            "silence_db": float(silence_db),
            "max_pause": float(max_pause),
            "lead_in_max": float(lead_in_max),
            "x_offset": max(0.0, min(1.0, float(x_offset))),
            "reframe_mode": "static crop, default, not measured",
            "music": "off (data unreliable)",
        },
        "hook_move": {
            "enabled": hook_requested,
            "hook_line": hook_line.strip() if hook_line else None,
            "applied": hook_applied,
        },
        "segments": segments,
        "remapped_words": remapped_words,
        "title": {
            "enabled": bool(title_enabled),
            "text": resolved_title if title_enabled else "",
            "start": 0.0,
            "duration": float(title_duration) if title_duration is not None else None,
            "basis": DATASET_COUNTS["title"],
        },
        "captions": {
            "enabled": bool(captions_enabled),
            "style": caption_style,
            "words_per_chunk": int(caption_words),
            "position": "lower-middle",
            "cues": cues,
            "basis": DATASET_COUNTS["captions"],
        },
        "overlays": list(overlays or []),
        "zoom_lines": list(zoom_lines or []),
        "warnings": warnings,
        "stats": {
            "source_duration": round(source_duration, 3),
            "output_duration": output_duration,
            "time_removed": time_removed,
            "segment_count": len(segments),
            "silences_detected": len(silences),
            "word_count": len(remapped_words),
        },
    }


def compute_edl_hash(edl: dict[str, Any]) -> str:
    """Return a deterministic SHA-256 fingerprint of an EDL dictionary."""
    canonical = json.dumps(edl, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def build_caption_timeline(
    cues: list[dict[str, Any]],
    output_duration: float,
    min_gap: float = 0.01,
) -> tuple[list[dict[str, Any]], list[dict[str, float]]]:
    """Build drift-free cumulative-boundary timeline entries and measurable gaps for ffconcat.

    Short inter-cue gaps smaller than ``min_gap`` are folded into the next cue's start cursor
    rather than dropped, so cumulative duration stays aligned with cue end timestamps.
    """
    entries: list[dict[str, Any]] = []
    gaps: list[dict[str, float]] = []
    cursor = 0.0

    for idx, cue in enumerate(cues):
        raw_start = float(cue["start"])
        raw_end = float(cue["end"])
        if raw_end <= cursor + min_gap:
            continue

        if raw_start - cursor >= min_gap:
            gap_dur = raw_start - cursor
            entries.append(
                {
                    "kind": "blank",
                    "start": cursor,
                    "end": raw_start,
                    "duration": gap_dur,
                }
            )
            if gap_dur >= 0.12:
                gaps.append({"start": round(cursor, 3), "end": round(raw_start, 3)})
            cursor = raw_start

        cue_start = cursor
        cue_dur = raw_end - cue_start
        if cue_dur <= 0:
            continue
        entries.append(
            {
                "kind": "cue",
                "cue_index": idx,
                "cue": cue,
                "start": cue_start,
                "end": raw_end,
                "duration": cue_dur,
            }
        )
        cursor = raw_end

    if output_duration > cursor + min_gap:
        tail_dur = output_duration - cursor
        entries.append(
            {
                "kind": "blank",
                "start": cursor,
                "end": output_duration,
                "duration": tail_dur,
            }
        )
        if tail_dur >= 0.12:
            gaps.append({"start": round(cursor, 3), "end": round(output_duration, 3)})

    return entries, gaps


def validate_output_not_source(source_path: str | Path, output_path: str | Path) -> None:
    """Raise ValueError if output_path resolves or hard-links to the same file as source_path."""
    src = Path(source_path).expanduser().resolve()
    dst = Path(output_path).expanduser().resolve()
    if src == dst:
        raise ValueError(
            f"Refusing to overwrite input file: {src}. Choose a different --out path."
        )
    if src.exists() and dst.exists() and os.path.samefile(src, dst):
        raise ValueError(
            f"Refusing to overwrite input file via hard link: {dst} -> {src}. "
            "Choose a different --out path."
        )


def validate_output_not_inputs(
    input_paths: list[str | Path | None],
    output_path: str | Path | None,
) -> None:
    """Validate that output_path does not match or alias any non-None input path."""
    if output_path is None:
        return
    for inp in input_paths:
        if inp is not None:
            validate_output_not_source(inp, output_path)


def parse_overlay_arg(spec: str) -> dict[str, Any]:
    """Parse PATH@START:END into an overlay dict."""
    if "@" not in spec:
        raise ValueError(f"Invalid overlay spec {spec!r}; expected PATH@START:END")
    raw_path, raw_span = spec.rsplit("@", 1)
    if ":" not in raw_span:
        raise ValueError(f"Invalid overlay timing {raw_span!r}; expected START:END")
    raw_start, raw_end = raw_span.split(":", 1)
    start = float(raw_start)
    end = float(raw_end)
    if end <= start or start < 0:
        raise ValueError(f"Overlay timing must satisfy 0 <= START < END; got {spec!r}")
    return {"path": raw_path, "start": round(start, 3), "end": round(end, 3)}


def parse_zoom_arg(spec: str) -> dict[str, Any]:
    """Parse START:END or START:END:SCALE into a zoom dict."""
    parts = spec.split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"Invalid zoom spec {spec!r}; expected START:END or START:END:SCALE")
    start = float(parts[0])
    end = float(parts[1])
    scale = float(parts[2]) if len(parts) == 3 else 1.12
    if end <= start or start < 0:
        raise ValueError(f"Zoom timing must satisfy 0 <= START < END; got {spec!r}")
    if scale <= 1.0 or scale > 2.0:
        raise ValueError(f"Zoom scale must be in (1.0, 2.0]; got {scale}")
    return {"start": round(start, 3), "end": round(end, 3), "scale": round(scale, 3)}


def is_image_path(path: str | Path) -> bool:
    """Return True if path has a known still-image extension."""
    return Path(path).suffix.lower() in _IMAGE_EXTENSIONS


def format_scorecard(metrics: dict[str, Any]) -> str:
    """Format the baseline edit scorecard text, ending verbatim with SCORECARD_FOOTER."""
    video_path = metrics.get("video", "unknown")
    width = metrics.get("width", 0)
    height = metrics.get("height", 0)
    is_vertical = bool(metrics.get("is_vertical_9_16", False))
    duration = float(metrics.get("duration", 0.0))
    has_audio = bool(metrics.get("has_audio", False))

    title_status = str(metrics.get("title_status", "not verified (no render manifest)"))
    captions_status = str(metrics.get("captions_status", "not verified (no render manifest)"))
    overlays_status = str(metrics.get("overlays_status", "not verified (no render manifest)"))
    caption_style = metrics.get("caption_style")
    font_used = metrics.get("font_used")

    silence_share = float(metrics.get("silence_share_pct", 0.0))
    silence_seconds = float(metrics.get("silence_seconds", 0.0))
    longest_pause = float(metrics.get("longest_pause_s", 0.0))
    pauses_over_limit = int(metrics.get("pauses_over_0_4s", 0))

    in_target_length = TARGET_DURATION_MIN_S <= duration <= TARGET_DURATION_MAX_S
    length_status = "IN RANGE (45 to 90s)" if in_target_length else "OUTSIDE 45 to 90s (warning)"

    lines = [
        "=== Reel Editor Baseline Scorecard ===",
        f"Video:              {video_path}",
        f"Format:             {width}x{height} ({'9:16 vertical' if is_vertical else 'not 9:16'})",
        f"Audio:              {'PRESENT' if has_audio else 'ABSENT'}",
        f"Duration:           {duration:.2f}s [{length_status}] ({DATASET_COUNTS['length']})",
        "",
        "Baseline items (small-account table stakes):",
        f"  Title on frame 1: {title_status} ({DATASET_COUNTS['title']})",
        f"  Captions:         {captions_status}"
        + (f" [style: {caption_style}]" if caption_style else "")
        + f" ({DATASET_COUNTS['captions']})",
        f"  Overlays/b-roll:  {overlays_status} ({DATASET_COUNTS['overlays']})",
        "",
        "Pacing and silence stats:",
        f"  Silence share:    {silence_share:.1f}% ({silence_seconds:.2f}s total)",
        f"  Longest pause:    {longest_pause:.2f}s (default cap 0.40s, not measured)",
        f"  Pauses > 0.4s:    {pauses_over_limit}",
    ]

    if metrics.get("source_silence_share_pct") is not None:
        src_share = float(metrics["source_silence_share_pct"])
        src_sec = float(metrics.get("source_silence_seconds", 0.0))
        removed_sec = max(0.0, src_sec - silence_seconds)
        lines.append(
            f"  Source silence:   {src_share:.1f}% ({src_sec:.2f}s) -> "
            f"removed {removed_sec:.2f}s ({src_share - silence_share:+.1f} pp)"
        )

    if font_used:
        lines.append(f"  Font used:        {font_used}")

    lines.append("")
    lines.append(SCORECARD_FOOTER)
    return "\n".join(lines)


def _parse_rate(rate_str: str | None) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return DEFAULT_FPS
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        den_f = float(den)
        if den_f == 0:
            return DEFAULT_FPS
        val = float(num) / den_f
        return val if val > 0 else DEFAULT_FPS
    val = float(rate_str)
    return val if val > 0 else DEFAULT_FPS


def probe_video(video_path: str | Path) -> dict[str, Any]:
    """Probe a video file with ffprobe, honoring display rotation metadata."""
    path = Path(video_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Video file not found: {path}")

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-print_format",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout)

    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v_stream is None:
        raise ValueError(f"No video stream found in {path}")

    coded_w = int(v_stream.get("width", 0))
    coded_h = int(v_stream.get("height", 0))

    raw_rotation = 0
    for side in v_stream.get("side_data_list", []):
        if "rotation" in side:
            raw_rotation = int(round(float(side["rotation"])))
            break
    if raw_rotation == 0:
        tag_rot = v_stream.get("tags", {}).get("rotate")
        if tag_rot is not None:
            raw_rotation = int(round(float(tag_rot)))

    rotation = raw_rotation % 360
    if rotation in (90, 270):
        display_w, display_h = coded_h, coded_w
    else:
        display_w, display_h = coded_w, coded_h

    if display_h > display_w:
        orientation = "vertical"
    elif display_w > display_h:
        orientation = "horizontal"
    else:
        orientation = "square"

    fmt_dur = data.get("format", {}).get("duration")
    stream_dur = v_stream.get("duration")
    duration = float(fmt_dur or stream_dur or 0.0)

    fps = _parse_rate(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate"))

    return {
        "path": str(path),
        "duration": round(duration, 3),
        "width": display_w,
        "height": display_h,
        "coded_width": coded_w,
        "coded_height": coded_h,
        "rotation": rotation,
        "orientation": orientation,
        "fps": round(fps, 3),
        "has_audio": a_stream is not None,
        "video_codec": v_stream.get("codec_name"),
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
    }


def run_silencedetect(
    video_path: str | Path,
    silence_db: float = DEFAULT_SILENCE_DB,
    min_duration: float = 0.25,
    duration: float | None = None,
) -> list[tuple[float, float]]:
    """Run ffmpeg silencedetect on a video and return parsed silence intervals."""
    path = Path(video_path).expanduser().resolve()
    if duration is None:
        meta = probe_video(path)
        duration = float(meta["duration"])
        if not meta["has_audio"]:
            return []

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(path),
        "-af",
        f"silencedetect=n={silence_db}dB:d={min_duration}",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return parse_silencedetect(proc.stderr, duration=duration)


def resolve_font(font_path: str | None = None, size: int = 64) -> tuple[Any, str]:
    """Resolve a scalable Pillow font with cross-platform fallback chain.

    Imports Pillow lazily so non-rendering code stays stdlib-only.
    """
    from PIL import ImageFont

    if font_path:
        explicit = Path(font_path).expanduser().resolve()
        if not explicit.is_file():
            raise FileNotFoundError(f"Specified font file not found: {explicit}")
        return ImageFont.truetype(str(explicit), size=size), str(explicit)

    candidates: list[str] = []
    env_font = os.environ.get("REEL_EDITOR_FONT")
    if env_font:
        candidates.append(env_font)
    candidates.extend(_SYSTEM_FONT_CANDIDATES)

    for candidate in candidates:
        p = Path(candidate).expanduser()
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), size=size), str(p)
            except OSError:
                continue

    fc_match = shutil.which("fc-match")
    if fc_match:
        try:
            proc = subprocess.run(
                [fc_match, "-f", "%{file}", "sans-serif:bold"],
                capture_output=True,
                text=True,
                check=False,
            )
            matched = proc.stdout.strip()
            if matched and Path(matched).is_file():
                return ImageFont.truetype(matched, size=size), matched
        except OSError:
            pass

    return ImageFont.load_default(size=size), "Pillow default (scalable)"


def write_json(path: str | Path, payload: Any) -> Path:
    """Write formatted UTF-8 JSON creating parent directories as needed."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return dest


def read_json(path: str | Path) -> Any:
    """Read UTF-8 JSON file."""
    return json.loads(Path(path).read_text(encoding="utf-8"))
