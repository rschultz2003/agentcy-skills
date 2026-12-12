"""Turn the analysis of a clip plus the editor's choices into a concrete edit plan.

The plan is always derived from scratch: source words, pauses and choices in, segments
and caption timings out. Nothing downstream stores a second copy that could drift.
"""

from __future__ import annotations

import re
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
    "loudness": -14.0,  # False means no gain, filter or limiter
    "font": None,
}
LEAD_PAD = 0.08
TAIL_PAD = 0.35


LOUDNESS_HELP = (
    "`loudness` is a target between -30 and -8 LUFS, such as -14. Use false (--no-loudness) "
    "for no levelling."
)
_TIME = re.compile(r"\s*(\d+(?:\.\d+)?)\s*s\s*", re.IGNORECASE)  # "12.5s"
_DECIMAL = re.compile(r"\s*\d+\.\d+\s*")
_LINES = re.compile(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*")  # "4" or "4-6"


def merged_edit(edit: dict[str, Any] | None) -> dict[str, Any]:
    """The editor's choices over the defaults, with their shapes checked."""
    if edit is not None and not isinstance(edit, dict):
        raise ValueError('Edit choices must be a set of named options, such as {"title": "..."}.')
    given = dict(edit or {})
    unknown = sorted(set(given) - set(DEFAULTS))
    if unknown:
        raise ValueError(f"Unknown edit option(s): {', '.join(unknown)}")
    out = dict(DEFAULTS)
    out.update({k: v for k, v in given.items() if v is not None})
    for key in ("drop", "zooms"):  # one line given as plain text means a list of one
        if isinstance(out[key], (str, int)):
            out[key] = [out[key]]
        if not isinstance(out[key], list):
            raise ValueError(f"`{key}` must be a list of lines.")
    if not isinstance(out["overlays"], list) or not all(
        isinstance(o, dict) for o in out["overlays"]
    ):
        raise ValueError(
            '`overlays` must be a list like [{"file": "chart.png", "at": "spoken phrase"}].'
        )
    if out["style"] not in draw.STYLES:
        raise ValueError(f"Unknown style '{out['style']}'. Choose from: {', '.join(draw.STYLES)}")
    if out["font"] and not Path(str(out["font"])).expanduser().is_file():
        raise ValueError(f"Font file not found: {out['font']}")
    try:
        out["max_pause"], out["pause"] = float(out["max_pause"]), float(out["pause"])
    except (TypeError, ValueError) as exc:
        raise ValueError("`max_pause` and `pause` must be numbers of seconds.") from exc
    if given.get("pause") is None:  # only max_pause was set: keep the shortened pause below it
        out["pause"] = min(out["pause"], round(0.6 * out["max_pause"], 3))
    if not 0.05 <= out["pause"] <= out["max_pause"]:
        raise ValueError(
            "Pauses are shortened to `pause` (--pause), which must be at least 0.05 seconds and "
            "no longer than `max_pause` (--max-pause)."
        )
    try:
        if isinstance(out["title_seconds"], bool):
            raise TypeError("yes or no is not a number of seconds")
        out["title_seconds"] = float(out["title_seconds"])
    except (TypeError, ValueError) as exc:
        raise ValueError("`title_seconds` (--title-seconds) must be a number of seconds.") from exc
    if out["loudness"] is True:  # "yes, level it" means the usual target
        out["loudness"] = DEFAULTS["loudness"]
    if out["loudness"] is not False:
        try:
            out["loudness"] = float(out["loudness"])
        except (TypeError, ValueError) as exc:
            raise ValueError(LOUDNESS_HELP) from exc
        if not -30.0 <= out["loudness"] <= -8.0:
            raise ValueError(LOUDNESS_HELP)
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


def _overlay_kind(path: Path) -> tuple[str | None, float | None, bool]:
    """What an overlay file is: ("image" | "video" | None, clip length, animated picture)."""
    try:
        from PIL import Image

        with Image.open(path) as img:
            img.load()
            return "image", None, bool(getattr(img, "is_animated", False))
    except Exception:  # not a picture Pillow can read: see whether it is a video
        pass
    try:
        return "video", float(media.probe(path)["duration"]), False
    except (media.MediaError, ValueError, KeyError):
        return None, None, False


def _sentence_range(sents: list[dict[str, Any]], text: Any) -> tuple[int, int] | None:
    """Word indices for a line given by its number in the printed transcript ("4" or "4-6")."""
    match = _LINES.fullmatch(str(text))
    if not match:
        return None
    first, last = int(match.group(1)), int(match.group(2) or match.group(1))
    by_number = {int(s["n"]): s for s in sents}
    if first not in by_number or last not in by_number or last < first:
        return None
    return int(by_number[first]["first"]), int(by_number[last]["last"])


def build_plan(
    analysis: dict[str, Any],
    words: list[dict[str, Any]],
    edit: dict[str, Any] | None = None,
    env: Any = None,
    language: str | None = None,
) -> dict[str, Any]:
    """Build the edit plan.

    `env` is the audio envelope (optional, improves cut placement). `language` is the
    transcript's language: fillers are only removed from English, because "um" and "er"
    are real words elsewhere.
    """
    opts = merged_edit(edit)
    probe = analysis["probe"]
    duration = float(probe["duration"])
    fps = media.output_fps(float(probe["fps"]))
    pauses = [tuple(p) for p in analysis.get("pauses", [])]
    sents = wordlib.sentences(words)  # numbered as `reel.py prepare` prints them
    words = audio.settle_words(words, pauses, duration)
    warnings: list[str] = list(analysis.get("warnings", []))
    pad_before = min(0.12, float(opts["pause"]) * 0.48)
    pad_after = float(opts["pause"]) - pad_before
    line = _Timeline(words, pauses, env, duration, pad_after, pad_before)
    count = len(words)
    english = str(language or "en").lower().startswith("en")

    def locate(text: Any, after: int = 0) -> tuple[int, int] | None:
        """A line by its number in the transcript, by a whole sentence, or by its words."""
        numbered = _sentence_range(sents, text)
        if numbered is not None or str(text).strip().isdigit():
            return numbered
        wanted = wordlib.tokens(str(text))
        for sent in sents:
            said = [
                t
                for w in words[sent["first"] : sent["last"] + 1]
                for t in wordlib.tokens(w["text"])
            ]
            if wanted and said == wanted and sent["first"] >= after:
                return int(sent["first"]), int(sent["last"])
        return wordlib.find_span(words, str(text), after=after) or wordlib.find_span(
            words, str(text)
        )

    def quote(span: tuple[int, int]) -> str:
        return " ".join(str(w["text"]) for w in words[span[0] : span[1] + 1])

    # 1. Decide what each word is: kept, a filler, dropped by request, or the moved hook.
    state = ["keep"] * count
    if english and not opts["keep_fillers"]:
        for i, word in enumerate(words):
            if wordlib.is_filler(str(word["text"])):
                state[i] = "filler"
    search_from = 0
    dropped: set[tuple[int, int]] = set()
    for phrase in opts["drop"] or []:
        span = locate(phrase, search_from)
        if span is None:
            warnings.append(
                f'Could not find "{phrase}" in the recording, so nothing was dropped for it.'
            )
            continue
        for i in range(span[0], span[1] + 1):
            state[i] = "drop"
        search_from = span[1] + 1
        dropped.add(span)

    hook_span: tuple[int, int] | None = None
    if opts["hook"]:
        span = locate(opts["hook"])
        if span is None:
            warnings.append(
                f'The opening line "{opts["hook"]}" is not said in this recording, so no line '
                "was moved. Record it, or choose a line from the transcript."
            )
        else:
            # A moved line has to be a whole sentence, or the part left behind is nonsense.
            first = next(s for s in sents if s["first"] <= span[0] <= s["last"])
            last = next(s for s in sents if s["first"] <= span[1] <= s["last"])
            whole = (int(first["first"]), int(last["last"]))
            if whole != span:
                warnings.append(
                    f'The opening line was widened to the whole sentence: "{quote(whole)}"'
                )
                span = whole
            if any(state[i] == "drop" for i in range(span[0], span[1] + 1)):
                warnings.append("The opening line is also being dropped, so nothing was moved.")
            elif any(state[i] == "keep" for i in range(0, span[0])):
                hook_span = span
                for i in range(span[0], span[1] + 1):
                    if state[i] == "keep":
                        state[i] = "hook"

    # 2. Cuts: long pauses first, then every run of words that is being removed. A moved
    #    line is tightened by the same cuts as everything else before it is lifted out.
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

    i = 0
    while i < count:
        if state[i] in ("keep", "hook"):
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
        i = j + 1

    # 3. Keep everything that is not cut, then lift the opening line's pieces to the front.
    keeps: list[tuple[float, float]] = []
    cursor = 0.0
    for a, b in _union(cuts):
        if a > cursor:
            keeps.append((cursor, a))
        cursor = max(cursor, b)
    if cursor < duration:
        keeps.append((cursor, duration))
    hook_range: tuple[float, float] | None = None
    if hook_span is not None:
        moved = [i for i in range(hook_span[0], hook_span[1] + 1) if state[i] == "hook"]
        if moved:
            hook_range = (line.start_of(moved[0]), line.end_of(moved[-1]))
    kept_mids = [_mid(w) for w, st in zip(words, state) if st in ("keep", "hook")]

    def pieces_of(lifted: tuple[float, float] | None):
        front: list[dict[str, Any]] = []
        body: list[dict[str, Any]] = []
        for a, b in keeps:
            pieces = [(a, b, False)]
            if lifted and min(b, lifted[1]) - max(a, lifted[0]) > 0:
                pieces = [
                    (a, min(b, lifted[0]), False),
                    (max(a, lifted[0]), min(b, lifted[1]), True),
                    (max(a, lifted[1]), b, False),
                ]
            for start, end, is_hook in pieces:
                if end - start <= 0:
                    continue
                has_word = any(start <= m <= end for m in kept_mids)
                if count and not has_word and end - start < 0.6:
                    continue  # a sliver of silence left between two cuts
                if end - start >= 0.12 or has_word:
                    (front if is_hook else body).append(
                        {"start": start, "end": end, "hook": is_hook}
                    )
        return front, body

    front, body = pieces_of(hook_range)
    if hook_span is not None and not front:
        # The line has no sound of its own to lift: every word of it is a filler, or the
        # speech model placed it inside a pause. Leave it where it is rather than lose it.
        warnings.append(
            f'The opening line "{quote(hook_span)}" could not be lifted out on its own, so '
            "the order was left as recorded. Choose a longer line."
        )
        for i in range(hook_span[0], hook_span[1] + 1):
            if state[i] == "hook":
                state[i] = "keep"
        hook_span = None
        front, body = pieces_of(None)
    segments = front + body
    if not segments:
        segments = [{"start": 0.0, "end": duration, "hook": False}]
        warnings.append("Nothing was left after the cuts, so the clip was kept whole.")

    last_frame = media.snap(duration, fps)
    snapped: list[dict[str, Any]] = []
    for seg in segments:
        start = media.snap(seg["start"], fps)
        end = min(last_frame, max(media.snap(seg["end"], fps), start + 2.0 / fps))
        prev = snapped[-1] if snapped else None
        if prev and prev["hook"] == seg["hook"] and prev["start"] <= start <= prev["end"]:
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
    title_spec = draw.STYLES[style]["title"]
    wanted_title = str(opts["title"] or "").strip()
    if wanted_title and not draw.clean_text(wanted_title, title_spec, opts["font"]).strip():
        warnings.append("The title has no letters the fonts can draw, so no title was added.")
        wanted_title = ""
    if wanted_title:
        seconds = float(opts["title_seconds"])
        title = draw.title_layout(wanted_title, style, framing, opts["font"])
        title["end"] = total if seconds <= 0 else round(min(total, max(1.0, seconds)), 3)
        title["own_font"] = draw.uses_own_font(title["text"], title_spec, opts["font"])
        if title["place"] == "under":
            title_bottom = int(title["bottom"])
        if len(title["text"].split()) > 9:
            warnings.append("The title is long. Seven words or fewer reads better on a phone.")
    caption_centre = layout.caption_centre(framing, title_bottom)
    spoken_text = " ".join(c["text"] for c in cues)
    missing = sorted(
        set(draw.left_out(spoken_text, cap_spec, opts["font"]))
        | set(draw.left_out(str(opts["title"] or ""), title_spec, opts["font"]))
    )
    if missing:
        warnings.append(
            "The fonts cannot draw "
            + " ".join(missing[:12])
            + ", so it was left off the screen. Emoji are not supported."
        )
    if not draw.can_draw(spoken_text, cap_spec, opts["font"]) or (
        title and not draw.can_draw(title["text"], title_spec, opts["font"])
    ):
        warnings.append(
            "No font on this machine has every letter in this text, so some will show as "
            "empty boxes. Pass --font with a font file that has them."
        )

    # 6. Overlays and zooms are anchored to spoken phrases, then mapped to output time.
    def out_time_of_phrase(phrase: Any) -> tuple[float, float] | None:
        """Where a phrase is heard in the finished video: its first unbroken stretch."""
        span = locate(phrase)
        if span is None:
            return None
        hits = sorted(
            (w for w in out_words if span[0] <= w["src"] <= span[1]), key=lambda w: w["start"]
        )
        if not hits:
            return None
        run = [hits[0]]
        for word in hits[1:]:
            if word["src"] != run[-1]["src"] + 1 or word["start"] - run[-1]["end"] > 1.0:
                break  # the rest of the phrase was moved or cut away from this part
            run.append(word)
        return run[0]["start"], run[-1]["end"]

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
        mode = str(item.get("mode") or "auto")
        if mode not in ("auto", "full", "card"):
            raise ValueError(f"Overlay mode must be full or card (got {mode}).")
        kind, clip_seconds, animated = _overlay_kind(path)
        if kind is None:
            warnings.append(
                f"Overlay {path.name} is not a picture or video this can read. It was left out."
            )
            continue
        at = item.get("at")
        if isinstance(at, float) and at.is_integer():
            at = int(at)
        start: float | None = None
        spoken = None
        clock = _TIME.fullmatch(at) if isinstance(at, str) else None
        if isinstance(at, bool) or at is None or not str(at).strip():
            pass
        elif clock:
            start = out_time_of_source(float(clock.group(1)))
        elif isinstance(at, float) or (isinstance(at, str) and _DECIMAL.fullmatch(at)):
            raise ValueError(
                f'Overlay {path.name}: write a time as "{str(at).strip()}s". A plain number '
                "is a line of the transcript."
            )
        else:  # a line number, a range of lines, or spoken words
            spoken = out_time_of_phrase(at)
            start = spoken[0] if spoken else None
        if start is None:
            where = (
                f"line {str(at).strip()} is not in the finished video"
                if _LINES.fullmatch(str(at))
                else f'could not place it at "{at}"'
            )
            warnings.append(f"Overlay {path.name}: {where}. It was left out.")
            continue
        try:
            asked = float(item.get("seconds") or 0.0)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Overlay seconds must be a number (got {item.get('seconds')})."
            ) from exc
        length = asked or (max(2.5, spoken[1] - spoken[0] + 0.6) if spoken else 3.0)
        end = min(total, start + max(0.8, length))
        if clip_seconds is not None:  # a clip cannot be shown for longer than it runs
            end = min(end, start + clip_seconds)
        if end - start < 0.5:
            warnings.append(
                f"Overlay {path.name} would be on screen for under half a second and was left out."
            )
            continue
        if animated:
            warnings.append(
                f"Overlay {path.name} is animated. Its first frame is shown as a still."
            )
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
        span_t = out_time_of_phrase(phrase)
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
    levelled = opts["loudness"] not in (None, False)
    if loud and levelled:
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
            "lines_dropped": len(dropped),
            "sounds_absorbed": int(analysis.get("absorbed", 0)),
            "words_in": count,
            "words_out": len(out_words),
            "cuts": max(0, len(segments) - 1),
        },
        "warnings": warnings,
        "edit": opts,
    }
