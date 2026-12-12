"""Inspect a finished video and report what is right and what needs a look.

Every line is measured from the rendered file, not assumed from the plan.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from . import (
    NOTE_NO_AUDIO,
    NOTE_NO_SPEECH,
    NOTE_NOISY,
    TARGET_H,
    TARGET_W,
    audio,
    faces,
    layout,
    media,
)

PASS, LOOK, FAIL, INFO = "ok", "look", "fail", "info"
_MARK = {PASS: "[ ok ]", LOOK: "[look]", FAIL: "[FAIL]", INFO: "[info]"}


def _layer_visible(frame: Any, layer_path: Path, offset_y: int = 0) -> bool | None:
    """True when the opaque pixels of a layer show up in the frame at the same place."""
    import numpy as np
    from PIL import Image

    if not layer_path.is_file():
        return None
    layer = np.asarray(Image.open(layer_path).convert("RGBA"), dtype=np.int16)
    solid = layer[:, :, 3] >= 250
    if int(solid.sum()) < 200:
        return None
    region = np.asarray(frame, dtype=np.int16)[
        offset_y : offset_y + layer.shape[0], : layer.shape[1], :
    ]
    if region.shape[:2] != layer.shape[:2]:
        return None
    diff = np.abs(region[solid] - layer[:, :, :3][solid]).mean()
    return bool(diff <= 38.0)


def _overlay_free_times(plan: dict[str, Any], count: int) -> list[float]:
    total = float(plan["duration"])
    busy = [(float(o["start"]), float(o["end"])) for o in plan.get("overlays", [])]
    times = []
    for i in range(count * 3):
        t = total * (i + 0.5) / (count * 3)
        if not any(a - 0.1 <= t <= b + 0.1 for a, b in busy):
            times.append(t)
    step = max(1, len(times) // count)
    return times[::step][:count]


def run(output: str | Path, manifest: dict[str, Any], layer_dir: str | Path) -> dict[str, Any]:
    """Measure the output. Returns {"items": [...], "verdict": ...}.

    `layer_dir` holds the title and caption pictures the render drew, which are compared
    with the finished frames. When one is missing, that line says it could not be checked.
    """
    output = Path(output)
    plan = manifest["plan"]
    layer_dir = Path(layer_dir)
    items: list[dict[str, str]] = []

    def add(level: str, name: str, detail: str) -> None:
        items.append({"level": level, "name": name, "detail": detail})

    info = media.probe(output)
    planned = float(plan["duration"])
    size_ok = (info["width"], info["height"]) == (TARGET_W, TARGET_H)
    length_ok = abs(info["duration"] - planned) <= 0.2
    sound = info.get("audio_duration")
    sound_ok = sound is None or abs(sound - info["duration"]) <= 0.25
    detail = f"{info['width']}x{info['height']}, {info['fps']:g} fps, {info['duration']:.1f}s"
    if not length_ok:
        detail += f" (expected {planned:.1f}s)"
    if not sound_ok:
        detail += f". The sound runs {sound:.1f}s, not the same as the picture"
    add(PASS if size_ok and length_ok and sound_ok else FAIL, "Format", detail)

    # Speaker framing
    framing = plan["framing"]
    src_face = framing.get("face", {})
    if not faces.available():
        add(LOOK, "Speaker", "Face detection is unavailable, so framing was not checked.")
    elif src_face.get("found"):
        times = _overlay_free_times(plan, 6)
        hits = 0
        for t in times:
            frame = media.grab_frame(output, t, max_side=faces.INPUT_SIDE)
            centres = [((b["x1"] + b["x2"]) / 2) / frame.size[0] for b in faces.detect(frame)]
            if any(0.12 <= c <= 0.88 for c in centres):
                hits += 1
        if not src_face.get("in_frame", True):
            add(
                FAIL,
                "Speaker",
                "The speaker sits outside the frame. Render again with --framing fit.",
            )
        elif not times:
            add(
                INFO,
                "Speaker",
                "Overlays cover the whole video, so the speaker's framing was not sampled.",
            )
        elif hits >= max(1, round(0.6 * len(times))):
            why = f": {framing['reason']}" if framing.get("reason") else ""
            add(
                PASS,
                "Speaker",
                f"Face in frame in {hits} of {len(times)} sampled frames "
                f"({framing['mode']} framing{why}).",
            )
        else:
            add(
                LOOK,
                "Speaker",
                f"Framed on the speaker, but the face was confirmed in only {hits} of {len(times)} "
                "finished frames. Look at one frame.",
            )
    elif framing["mode"] == "fit":
        add(
            INFO,
            "Speaker",
            "No face in the source. The whole picture is shown over a blurred background.",
        )
    elif framing["mode"] == "full":
        add(
            INFO,
            "Speaker",
            "No face found in the source. The picture is already vertical and is shown whole.",
        )
    else:
        add(
            LOOK,
            "Speaker",
            "No face found in the source, so the crop is centred. Look at a frame to confirm.",
        )

    # Title
    title = manifest.get("title")
    if title:
        first = media.grab_frame(output, 0.0)
        seen = _layer_visible(first, layer_dir / title["png"])
        lines = len(title["lines"])
        if title.get("place") == "under":
            where = "under the speaker's chin"
        elif framing["mode"] == "fit":
            where = "above the picture"
        else:
            where = "above the speaker" if src_face.get("found") else "at the top"
        if seen is False:
            add(FAIL, "Title", "The title is not visible on the first frame.")
        elif seen is None:
            add(LOOK, "Title", "Could not be checked: the render's working files are missing.")
        elif not title.get("clear", True):
            what = "the speaker's face" if src_face.get("found") else "the picture"
            add(LOOK, "Title", f'"{title["text"]}" does not fit clear of {what}. Shorten it.')
        elif not title.get("own_font", True):
            add(
                LOOK,
                "Title",
                f"Drawn in a {title['font']} because the style's font lacks some of its "
                "letters. Look at it, or pass --font.",
            )
        else:
            add(
                PASS,
                "Title",
                f"On screen from the first frame, {lines} line{'s' if lines > 1 else ''}, {where}.",
            )
    else:
        add(
            INFO,
            "Title",
            "None. Add one with --title: text on screen in the first second says what this is.",
        )

    # Captions
    captions = manifest.get("captions")
    if captions and captions["cues"]:
        cues = captions["cues"]
        step = max(1, len(cues) // 6)
        sample = cues[::step][:6]
        seen_each = [
            _layer_visible(
                media.grab_frame(output, min(float(cue["sample_at"]), planned - 0.05)),
                layer_dir / cue["png"],
                int(captions["top"]),
            )
            for cue in sample
        ]
        shown = sum(1 for seen in seen_each if seen)
        small = sum(1 for c in cues if c.get("size", 99) < 50)
        if any(seen is False for seen in seen_each):
            add(
                FAIL,
                "Captions",
                f"Only {shown} of {len(sample)} sampled captions are visible at their time.",
            )
        elif any(seen is None for seen in seen_each):
            add(LOOK, "Captions", "Could not be checked: the render's working files are missing.")
        elif small:
            add(LOOK, "Captions", f"{len(cues)} captions, {small} shrunk to fit a long word.")
        else:
            add(
                PASS,
                "Captions",
                f"{len(cues)} captions, timed from the kept speech, "
                f"{shown} of {len(sample)} sampled are on screen.",
            )
    elif plan["edit"].get("captions"):
        if info["has_audio"]:
            add(LOOK, "Captions", "None: no speech was recognised in this clip.")
        else:
            add(INFO, "Captions", "None: the clip has no audio track.")
    else:
        add(INFO, "Captions", "Turned off.")

    # Pauses and loudness, measured on the rendered audio
    silent_track = False
    if info["has_audio"]:
        with tempfile.TemporaryDirectory() as tmp:
            samples, rate = media.read_wav(media.extract_wav(output, Path(tmp) / "out.wav"))
        env = audio.envelope_db(samples, rate)
        levels = audio.measure_levels(env)
        limit = float(plan["edit"]["max_pause"]) + 0.15
        silent_track = levels.speech_db < -60.0
        if silent_track:
            add(
                INFO,
                "Audio",
                "The sound track is silent, so pauses and loudness were not measured.",
            )
        elif not levels.reliable:
            add(
                LOOK,
                "Pauses",
                "Background sound is too close to the voice to measure pauses. Listen once.",
            )
        else:
            longest = audio.longest_pause(audio.find_pauses(env, levels), info["duration"])
            removed = float(plan["stats"]["removed_seconds"])
            absorbed = int(plan["stats"].get("sounds_absorbed", 0))
            extra = (
                f", including {absorbed} short sound{'s' if absorbed != 1 else ''} with no "
                "words in (a breath or a click)"
                if absorbed
                else ""
            )
            add(
                PASS if longest <= limit else LOOK,
                "Pauses",
                f"Longest pause {longest:.2f}s. Removed {removed:.1f}s in total{extra}.",
            )
        loud = None if silent_track else media.measure_loudness(output)
        target = plan["edit"].get("loudness")
        if silent_track:
            pass
        elif loud is None:
            add(LOOK, "Loudness", "Could not measure loudness.")
        elif target in (None, False):
            add(
                INFO,
                "Loudness",
                f"{loud['lufs']:.1f} LUFS, peak {loud['true_peak']:.1f} dB. "
                "Not levelled, as asked.",
            )
        else:
            good = abs(loud["lufs"] - float(target)) <= 1.6 and loud["true_peak"] <= -0.4
            add(
                PASS if good else LOOK,
                "Loudness",
                f"{loud['lufs']:.1f} LUFS, peak {loud['true_peak']:.1f} dB.",
            )
    else:
        add(INFO, "Audio", "None in the source, so pauses and loudness were not measured.")

    skip_notes = {NOTE_NO_AUDIO, NOTE_NO_SPEECH}  # already said on the Captions line
    if silent_track:
        skip_notes.add(NOTE_NOISY)
    for note in list(plan.get("warnings", [])) + list(manifest.get("notes", [])):
        if note not in skip_notes:
            add(LOOK, "Note", note)

    levels_seen = {i["level"] for i in items}
    verdict = "fail" if FAIL in levels_seen else ("look" if LOOK in levels_seen else "ok")
    return {"output": str(output), "items": items, "verdict": verdict, "safe_top": layout.SAFE_TOP}


def caption_sync(
    output: str | Path, plan: dict[str, Any], *, model_name: str, language: str | None = None
):
    """Listen to the finished video and compare when each word is heard with its caption.

    Returns {"matched", "words", "median", "most", "largest", "largest_word",
    "largest_at"} or None when there is nothing to compare. "most" is the offset nine
    words in ten are within. This is the one check that needs the speech model again.
    It listens with the same model that wrote the captions, so it measures timing: a
    word the model mishears the same way twice still counts as matched.
    """
    import statistics

    from . import speech
    from . import words as wordlib

    shown = [
        (wordlib.tokens(w["text"]), float(w["start"]), str(w["text"]))
        for cue in plan["cues"]
        for w in cue["words"]
    ]
    shown = [(t[0], start, text) for t, start, text in shown if t]
    if not shown:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        samples, _rate = media.read_wav(media.extract_wav(output, Path(tmp) / "out.wav"))
    heard_words = speech.transcribe(samples, model_name=model_name, language=language)["words"]
    heard = [(wordlib.tokens(w["text"]), float(w["start"])) for w in heard_words]
    heard = [(t[0], start) for t, start in heard if t]
    gaps: list[tuple[float, str, float]] = []
    cursor = 0
    for token, at, text in shown:  # each caption word must be heard within a second of it
        best = None
        for k in range(cursor, len(heard)):
            if heard[k][1] > at + 1.0:
                break
            if heard[k][1] >= at - 1.0 and heard[k][0] == token:
                if best is None or abs(heard[k][1] - at) < abs(heard[best][1] - at):
                    best = k
        if best is not None:
            gaps.append((abs(heard[best][1] - at), text, at))
            cursor = best + 1
    result = {"matched": len(gaps), "words": len(shown), "median": None, "most": None,
              "largest": None, "largest_word": None, "largest_at": None}  # fmt: skip
    if gaps:
        gaps.sort()
        # The largest single offset is taken from longer words only. A short common word
        # ("I", "the") is easily paired with the same word a moment later when the model
        # misses one, which would report a gap that is not there.
        telling = [g for g in gaps if len(wordlib.tokens(g[1])[0]) >= 4] or gaps
        result.update(
            {
                "median": round(statistics.median(g[0] for g in gaps), 3),
                "most": round(gaps[min(len(gaps) - 1, int(0.9 * len(gaps)))][0], 3),
                "largest": round(telling[-1][0], 3),
                "largest_word": telling[-1][1],
                "largest_at": round(telling[-1][2], 2),
            }
        )
    return result


def add_sync(report: dict[str, Any], sync: dict[str, Any] | None) -> dict[str, Any]:
    """Fold a caption sync measurement into a report made by `run`."""
    if sync is None:
        return report
    if not sync["matched"] or sync["matched"] < 0.6 * sync["words"]:
        level = LOOK
        detail = (
            f"Only {sync['matched']} of {sync['words']} caption words were heard within a "
            "second of their caption. Watch it once with the sound on."
        )
    else:
        detail = (
            f"{sync['matched']} of {sync['words']} caption words heard back. Typical offset "
            f"{sync['median']:.2f}s, nine in ten within {sync['most']:.2f}s, "
            f"largest {sync['largest']:.2f}s."
        )
        if sync["median"] > 0.15 or sync["most"] > 0.4:
            level = FAIL
        elif sync["largest"] > 0.5:
            level = LOOK
            detail += (
                f' Look at "{sync["largest_word"]}" near {sync["largest_at"]:.1f}s: its caption '
                "is early or late."
            )
        else:
            level = PASS
    at = next(
        (n for n, i in enumerate(report["items"]) if i["name"] == "Captions"),
        len(report["items"]) - 1,
    )
    report["items"].insert(at + 1, {"level": level, "name": "Sync", "detail": detail})
    seen = {i["level"] for i in report["items"]}
    report["verdict"] = "fail" if FAIL in seen else ("look" if LOOK in seen else "ok")
    return report


def format_report(report: dict[str, Any]) -> str:
    lines = [f"Edit check: {Path(report['output']).name}"]
    width = max(len(i["name"]) for i in report["items"])
    for item in report["items"]:
        lines.append(f"  {_MARK[item['level']]} {item['name'].ljust(width)}  {item['detail']}")
    summary = {
        "ok": "All checks passed.",
        "look": "Rendered. Lines marked [look] are worth a glance before posting.",
        "fail": "Rendered, but lines marked [FAIL] need fixing before this is posted.",
    }[report["verdict"]]
    lines.append(summary)
    return "\n".join(lines)
