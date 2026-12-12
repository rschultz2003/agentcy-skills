"""Turn the analysis of a clip plus the editor's choices into a concrete edit plan.

The plan is always derived from scratch: source words, pauses and choices in, segments
and caption timings out. Nothing downstream stores a second copy that could drift.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import audio, draw, layout, media
from . import words as wordlib

DEFAULTS: dict[str, Any] = {
    "title": None,
    "title_seconds": 4.0,  # 0 keeps the title up for the whole video
    "hook": None,
    "drop": [],
    "keep_fillers": False,
    "style": "clean",
    "captions": True,
    "highlight": None,  # None means the style decides
    "max_pause": 0.45,  # pauses up to this long are left alone
    "pause": 0.25,  # what a longer pause is shortened to
    "framing": "auto",
    "overlays": [],
    "zooms": [],
    "punch_cuts": False,
    "loudness": -14.0,
    "font": None,
}
LEAD_PAD = 0.08
TAIL_PAD = 0.35
IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})


def merged_edit(edit: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(DEFAULTS)
    unknown = sorted(set(edit or {}) - set(DEFAULTS))
    if unknown:
        raise ValueError(f"Unknown edit option(s): {', '.join(unknown)}")
    out.update({k: v for k, v in (edit or {}).items() if v is not None})
    if out["style"] not in draw.STYLES:
        raise ValueError(f"Unknown style '{out['style']}'. Choose from: {', '.join(draw.STYLES)}")
    if not 0.05 <= float(out["pause"]) <= float(out["max_pause"]):
        raise ValueError("`pause` must be between 0.05 and `max_pause`.")
    return out


def _mid(word: dict[str, Any]) -> float:
    return (float(word["start"]) + float(word["end"])) / 2.0


class _Timeline:
    """Cut points between words, placed inside real pauses wherever one exists."""

    def __init__(self, words, pauses, env, duration, pad_after, pad_before):
        self.words, self.pauses, self.env, self.duration = words, pauses, env, duration
        self.pad_after, self.pad_before = pad_after, pad_before

    def pause_between(self, left: int, right: int) -> tuple[float, float] | None:
        t0, t1 = _mid(self.words[left]), _mid(self.words[right])
        best, best_overlap = None, 0.04
        for a, b in self.pauses:
            overlap = min(b, t1) - max(a, t0)
            if overlap > best_overlap:
                best, best_overlap = (a, b), overlap
        return best

    def _join(self, left: int, right: int) -> float:
        """A cut point between two words with no pause between them: the quietest moment."""
        gap_a, gap_b = float(self.words[left]["end"]), float(self.words[right]["start"])
        between = (gap_a + gap_b) / 2.0
        if self.env is None:
            return between
        return audio.quietest_point(self.env, between, max(0.08, abs(gap_b - gap_a) / 2.0 + 0.05))

    def end_of(self, index: int) -> float:
        """Where kept audio should stop after word `index`."""
        if index >= len(self.words) - 1:
            pause = next((p for p in self.pauses if p[1] >= self.duration - 0.03), None)
            end = float(self.words[index]["end"])
            return min(self.duration, (pause[0] if pause else end) + TAIL_PAD)
        pause = self.pause_between(index, index + 1)
        if pause:
            return min(pause[0] + self.pad_after, pause[1])
        return self._join(index, index + 1)

    def start_of(self, index: int) -> float:
        """Where kept audio should begin before word `index`."""
        if index <= 0:
            pause = next((p for p in self.pauses if p[0] <= 0.03), None)
            onset = pause[1] if pause else float(self.words[0]["start"])
            return max(0.0, onset - LEAD_PAD)
        pause = self.pause_between(index - 1, index)
        if pause:
            return max(pause[1] - self.pad_before, pause[0])
        return self._join(index - 1, index)


def _union(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for a, b in sorted(i for i in intervals if i[1] > i[0]):
        if out and a <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _overlay_kind(path: Path) -> str:
    return "image" if path.suffix.lower() in IMAGE_EXTS else "video"


def build_plan(
    analysis: dict[str, Any],
    words: list[dict[str, Any]],
    edit: dict[str, Any] | None = None,
    env: Any = None,
) -> dict[str, Any]:
    """Build the edit plan. `env` is the audio envelope (optional, improves cut placement)."""
    opts = merged_edit(edit)
    probe = analysis["probe"]
    duration = float(probe["duration"])
    fps = media.output_fps(float(probe["fps"]))
    pauses = [tuple(p) for p in analysis.get("pauses", [])]
    words = audio.settle_words(words, pauses, duration)
    warnings: list[str] = list(analysis.get("warnings", []))
    pad_before = min(0.12, float(opts["pause"]) * 0.48)
    pad_after = float(opts["pause"]) - pad_before
    line = _Timeline(words, pauses, env, duration, pad_after, pad_before)
    count = len(words)

    # 1. Decide what each word is: kept, a filler, dropped by request, or the moved hook.
    state = ["keep"] * count
    if not opts["keep_fillers"]:
        for i, word in enumerate(words):
            if wordlib.is_filler(str(word["text"])):
                state[i] = "filler"
    search_from = 0
    dropped_lines = 0
    for phrase in opts["drop"] or []:
        span = wordlib.find_span(words, str(phrase), after=search_from) or wordlib.find_span(
            words, str(phrase)
        )
        if span is None:
            warnings.append(
                f'Could not find "{phrase}" in the recording, so nothing was dropped for it.'
            )
            continue
        for i in range(span[0], span[1] + 1):
            state[i] = "drop"
        search_from = span[1] + 1
        dropped_lines += 1

    hook_span: tuple[int, int] | None = None
    if opts["hook"]:
        span = wordlib.find_span(words, str(opts["hook"]))
        if span is None:
            warnings.append(
                f'The hook "{opts["hook"]}" is not said in this recording, so no line was moved. '
                "Record it, or choose a line from the transcript."
            )
        elif any(state[i] == "drop" for i in range(span[0], span[1] + 1)):
            warnings.append("The hook overlaps a dropped line, so it was left where it is.")
        elif any(state[i] == "keep" for i in range(0, span[0])):
            hook_span = span
            for i in range(span[0], span[1] + 1):
                state[i] = "hook"

    # 2. Cuts: long pauses first, then every run of words that is leaving its place.
    cuts: list[tuple[float, float]] = []
    fillers_removed = 0
    for a, b in pauses:
        if a <= 0.03:
            if b - LEAD_PAD > 0.05:
                cuts.append((0.0, b - LEAD_PAD))
        elif b >= duration - 0.03:
            if duration - (a + TAIL_PAD) > 0.05:
                cuts.append((a + TAIL_PAD, duration))
        elif b - a > float(opts["max_pause"]):
            cuts.append((a + pad_after, b - pad_before))
    pause_seconds = sum(b - a for a, b in _union(cuts))

    hook_range: tuple[float, float] | None = None
    i = 0
    while i < count:
        if state[i] == "keep":
            i += 1
            continue
        kind, j = state[i], i
        while j + 1 < count and state[j + 1] == kind:
            j += 1
        left = 0.0 if i == 0 else line.end_of(i - 1)
        right = duration if j == count - 1 else line.start_of(j + 1)
        if right > left:
            cuts.append((left, right))
            if kind == "filler":
                fillers_removed += j - i + 1
        if kind == "hook":
            hook_range = (line.start_of(i), line.end_of(j))
        i = j + 1

    # 3. Keep everything that is not cut. Slivers with no word in them are discarded.
    keeps: list[tuple[float, float]] = []
    cursor = 0.0
    for a, b in _union(cuts):
        if a > cursor:
            keeps.append((cursor, a))
        cursor = max(cursor, b)
    if cursor < duration:
        keeps.append((cursor, duration))
    kept_mids = [_mid(w) for w, s in zip(words, state) if s == "keep"]
    segments: list[dict[str, Any]] = []
    if hook_range and hook_range[1] - hook_range[0] > 0.1:
        segments.append({"start": hook_range[0], "end": hook_range[1], "hook": True})
    for a, b in keeps:
        has_word = any(a <= m <= b for m in kept_mids)
        if b - a >= 0.12 or has_word:
            if count and not has_word and b - a < 0.6:
                continue  # leftover sliver of silence between two cuts
            segments.append({"start": a, "end": b, "hook": False})
    if not segments:
        segments = [{"start": 0.0, "end": duration, "hook": False}]
        warnings.append("Nothing was left after the cuts, so the clip was kept whole.")

    last_frame = media.snap(duration, fps)
    snapped: list[dict[str, Any]] = []
    for seg in segments:
        start = media.snap(seg["start"], fps)
        end = min(last_frame, max(media.snap(seg["end"], fps), start + 2.0 / fps))
        prev = snapped[-1] if snapped else None
        if prev and not prev["hook"] and not seg["hook"] and start <= prev["end"]:
            prev["end"] = max(prev["end"], end)  # the cut between them was under a frame
            continue
        if end > start:
            snapped.append({"start": start, "end": end, "hook": seg["hook"]})
    segments = snapped
    out_cursor = 0.0
    for seg in segments:
        seg["out_start"] = round(out_cursor, 6)
        out_cursor += seg["end"] - seg["start"]
    total = round(out_cursor, 3)

    # 4. Place every kept word on the output timeline.
    out_words: list[dict[str, Any]] = []
    for idx, word in enumerate(words):
        if state[idx] not in ("keep", "hook"):
            continue
        pool = [s for s in segments if s["hook"] == (state[idx] == "hook")]
        if not pool:
            continue
        start, end = float(word["start"]), float(word["end"])
        seg = max(pool, key=lambda s: min(end, s["end"]) - max(start, s["start"]))
        if min(end, seg["end"]) - max(start, seg["start"]) <= 0:
            seg = min(pool, key=lambda s: min(abs(start - s["end"]), abs(end - s["start"])))
        o_start = seg["out_start"] + min(max(start, seg["start"]), seg["end"]) - seg["start"]
        o_end = seg["out_start"] + min(max(end, seg["start"]), seg["end"]) - seg["start"]
        seg_out_end = seg["out_start"] + seg["end"] - seg["start"]
        if o_end - o_start < 0.06:
            o_start = max(seg["out_start"], min(o_start, seg_out_end - 0.06))
            o_end = min(seg_out_end, o_start + 0.06)
        out_words.append({"text": str(word["text"]), "start": o_start, "end": o_end, "src": idx})
    out_words.sort(key=lambda w: (w["start"], w["src"]))
    for prev, cur in zip(out_words, out_words[1:]):
        if cur["start"] < prev["end"]:
            prev["end"] = max(prev["start"] + 0.02, cur["start"])

    # 5. Layout, captions and title.
    framing = layout.choose_framing(
        int(probe["width"]), int(probe["height"]), analysis.get("face", {}), str(opts["framing"])
    )
    style = str(opts["style"])
    cap_spec = draw.STYLES[style]["caption"]
    highlight = (
        bool(cap_spec.get("highlight_default"))
        if opts["highlight"] is None
        else bool(opts["highlight"])
    )
    cues: list[dict[str, Any]] = []
    if opts["captions"] and out_words:
        cues = wordlib.build_cues(
            out_words, max_words=int(cap_spec["max_words"]), max_chars=int(cap_spec["max_chars"])
        )
        for cue in cues:
            cue["end"] = round(min(cue["end"], total), 3)

    title = None
    title_bottom = None
    if opts["title"] and str(opts["title"]).strip():
        seconds = float(opts["title_seconds"])
        title = draw.title_layout(str(opts["title"]), style, framing, opts["font"])
        title["end"] = total if seconds <= 0 else round(min(total, max(1.0, seconds)), 3)
        title["hits_face"] = title["place"] == "top" and layout.title_hits_face(
            framing, title["bottom"]
        )
        if title["place"] == "under":
            title_bottom = int(title["bottom"])
        if len(title["text"].split()) > 9:
            warnings.append("The title is long. Seven words or fewer reads better on a phone.")
    caption_centre = layout.caption_centre(framing, title_bottom)
    on_screen = " ".join([c["text"] for c in cues] + ([title["text"]] if title else []))
    if not draw.can_draw(on_screen, cap_spec, opts["font"]):
        warnings.append(
            "No font on this machine has every character in this text, so some will show as "
            "empty boxes. Pass --font with a font file that has them."
        )

    # 6. Overlays and zooms are anchored to spoken phrases, then mapped to output time.
    def out_time_of_phrase(phrase: str) -> tuple[float, float] | None:
        span = wordlib.find_span(words, phrase)
        if span is None:
            return None
        hits = [w for w in out_words if span[0] <= w["src"] <= span[1]]
        return (hits[0]["start"], hits[-1]["end"]) if hits else None

    def out_time_of_source(t: float) -> float | None:
        for seg in segments:
            if seg["start"] <= t <= seg["end"]:
                return seg["out_start"] + t - seg["start"]
        return None

    overlays: list[dict[str, Any]] = []
    for item in opts["overlays"] or []:
        path = Path(str(item.get("file", ""))).expanduser()
        if not path.is_file():
            warnings.append(f"Overlay file not found: {path}. It was left out.")
            continue
        at = item.get("at")
        start: float | None
        spoken = None
        if isinstance(at, (int, float)):
            start = out_time_of_source(float(at))
        else:
            spoken = out_time_of_phrase(str(at)) if at else None
            start = spoken[0] if spoken else None
        if start is None:
            warnings.append(f'Overlay {path.name}: could not place it at "{at}". It was left out.')
            continue
        length = float(
            item.get("seconds") or (max(2.5, spoken[1] - spoken[0] + 0.6) if spoken else 3.0)
        )
        end = min(total, start + max(0.8, length))
        if end - start < 0.5:
            warnings.append(f"Overlay {path.name} falls at the very end and was left out.")
            continue
        kind = _overlay_kind(path)
        mode = str(item.get("mode") or "auto")
        if mode not in ("auto", "full", "card"):
            raise ValueError(f"Overlay mode must be auto, full or card (got {mode}).")
        overlays.append(
            {
                "file": str(path.resolve()),
                "kind": kind,
                "mode": mode,
                "start": round(start, 3),
                "end": round(end, 3),
            }
        )

    zooms: list[dict[str, float]] = []
    for phrase in opts["zooms"] or []:
        span_t = out_time_of_phrase(str(phrase))
        if span_t is None:
            warnings.append(f'Zoom: could not find "{phrase}" in the kept speech.')
            continue
        zooms.append(
            {
                "start": round(max(0.0, span_t[0] - 0.05), 3),
                "end": round(min(total, span_t[1] + 0.12), 3),
                "scale": 1.12,
            }
        )
    if opts["punch_cuts"]:
        for n, seg in enumerate(segments):
            if n % 2 == 1:
                zooms.append(
                    {
                        "start": seg["out_start"],
                        "end": round(seg["out_start"] + seg["end"] - seg["start"], 6),
                        "scale": 1.07,
                    }
                )

    loud = analysis.get("loudness")
    gain = 0.0
    if loud and opts["loudness"] is not None:
        gain = round(min(24.0, max(-20.0, float(opts["loudness"]) - float(loud["lufs"]))), 2)

    if total < 3.0:
        warnings.append("The finished video is under three seconds long.")
    return {
        "version": 2,
        "source": probe,
        "fps": fps,
        "duration": total,
        "segments": [
            {k: (round(v, 6) if isinstance(v, float) else v) for k, v in s.items()}
            for s in segments
        ],
        "framing": framing,
        "style": style,
        "font": opts["font"],
        "highlight": highlight,
        "caption_centre": caption_centre,
        "cues": cues,
        "title": title,
        "overlays": overlays,
        "zooms": zooms,
        "gain_db": gain,
        "hook_moved": hook_span is not None and bool(segments and segments[0]["hook"]),
        "stats": {
            "source_seconds": round(duration, 2),
            "output_seconds": total,
            "removed_seconds": round(max(0.0, duration - total), 2),
            "removed_pause_seconds": round(min(pause_seconds, max(0.0, duration - total)), 2),
            "fillers_removed": fillers_removed,
            "lines_dropped": dropped_lines,
            "sounds_absorbed": int(analysis.get("absorbed", 0)),
            "words_in": count,
            "words_out": len(out_words),
            "cuts": max(0, len(segments) - 1),
        },
        "warnings": warnings,
        "edit": opts,
    }
