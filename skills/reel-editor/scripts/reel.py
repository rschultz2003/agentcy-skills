#!/usr/bin/env python3
"""reel.py: turn a raw talking clip into a finished 9:16 short video.

    reel.py doctor [--fix]                 check this machine, download the speech model
    reel.py prepare CLIP                   transcribe and analyse; prints the transcript
    reel.py transcript WORK                print that transcript again
    reel.py fix WORK --replace "a=>b"      correct misheard words before captions are made
    reel.py render CLIP_OR_WORK [options]  cut, frame, title, caption, export, then check
    reel.py sheet VIDEO                    save one picture of frames from across the video
    reel.py check VIDEO                    re-run the edit check on a rendered video

Everything runs on this machine. Nothing is uploaded.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from reel_lib import (  # noqa: E402
    ANALYSIS_VERSION,
    NOTE_NO_AUDIO,
    NOTE_NO_SPEECH,
    NOTE_NOISY,
    VERSION,
    audio,
    check,
    draw,
    faces,
    media,
    plan,
    render,
    speech,
)
from reel_lib import words as wordlib  # noqa: E402

VIDEO_HINT = "Give the path to a video file, or to a work folder made by `reel.py prepare`."


class UserError(Exception):
    """Something the person running the command can fix."""


def _clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def _work_dir(clip: Path, given: str | None) -> Path:
    return Path(given).expanduser().resolve() if given else Path.cwd() / "reel-work" / clip.stem


def _load_work(work: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        analysis = media.read_json(work / "analysis.json")
        transcript = media.read_json(work / "transcript.json")
    except FileNotFoundError as exc:
        raise UserError(
            f"{work} is not a prepared work folder. Run `reel.py prepare CLIP` first."
        ) from exc
    except ValueError as exc:
        raise UserError(f"{exc} Delete {work} and run `reel.py prepare CLIP` again.") from exc
    if analysis.get("version") != ANALYSIS_VERSION:
        raise UserError(
            f"{work} was prepared by a different version. Run `reel.py prepare CLIP` again."
        )
    return analysis, transcript


def _stamp(clip: Path) -> list[int]:
    """Size and modified time, to notice when a clip was replaced by another with the same name."""
    stat = clip.stat()
    return [stat.st_size, stat.st_mtime_ns]


def _envelope(work: Path):
    wav = work / "audio.wav"
    if not wav.is_file():
        return None
    samples, rate = media.read_wav(wav)
    return audio.envelope_db(samples, rate)


# ---------------------------------------------------------------- prepare


def prepare(
    clip: Path,
    work: Path,
    *,
    model: str | None,
    language: str | None,
    vocab: str | None,
    transcript: bool = True,
    quiet: bool = False,
) -> Path:
    def say(text: str) -> None:
        if not quiet:
            print(text, flush=True)

    model = model or speech.DEFAULT_MODEL
    info = media.probe(clip)
    work.mkdir(parents=True, exist_ok=True)
    try:  # corrections made to an earlier transcript of this clip are worth keeping
        old_fixes = list(media.read_json(work / "transcript.json").get("fixes", []))
    except (OSError, ValueError):
        old_fixes = []
    warnings: list[str] = []
    analysis: dict[str, Any] = {
        "version": ANALYSIS_VERSION,
        "probe": info,
        "stamp": _stamp(clip),
        "pauses": [],
        "absorbed": 0,
        "pause_source": "none",
        "levels": None,
        "loudness": None,
    }
    words: list[dict[str, Any]] = []
    language_found = language or "unknown"

    if info["has_audio"]:
        import numpy as np

        say("Reading the audio...")
        samples, rate = media.read_wav(media.extract_wav(clip, work / "audio.wav"))
        wanted = int(round(float(info["duration"]) * rate))
        if len(samples) > wanted + rate // 4:
            warnings.append(
                f"The sound runs {(len(samples) - wanted) / rate:.1f}s longer than the picture. "
                "The extra sound was left out."
            )
        elif wanted - len(samples) > rate // 4:
            warnings.append(
                f"The sound stops {(wanted - len(samples)) / rate:.1f}s before the picture "
                "does. The rest is silent."
            )
        # Line the sound up with the picture: cut what runs past it, pad what stops short.
        samples = np.pad(samples[:wanted], (0, max(0, wanted - len(samples))))
        env = audio.envelope_db(samples, rate)
        levels = audio.measure_levels(env)
        silent = levels.speech_db < -60.0
        analysis["levels"] = {
            "noise_db": levels.noise_db,
            "speech_db": levels.speech_db,
            "snr_db": round(levels.snr_db, 1),
            "reliable": levels.reliable,
        }
        pauses = [] if silent else audio.find_pauses(env, levels)
        if transcript and not silent:
            say(f"Transcribing with the '{model}' speech model (first run loads it)...")
            result = speech.transcribe(samples, model_name=model, language=language, vocab=vocab)
            words, language_found = result["words"], result["language"]
        if silent:
            warnings.append("The sound track is silent, so nothing was transcribed or cut.")
        elif transcript and not words:
            warnings.append(NOTE_NO_SPEECH)
        pauses, absorbed = audio.merge_across_noises(
            pauses, [(w["start"], w["end"]) for w in words]
        )
        source = "audio"
        if words:
            extra = audio.pauses_from_words(words, pauses)
            if extra:
                pauses = sorted(pauses + extra)
                source = "audio and transcript" if levels.reliable else "transcript"
        if not levels.reliable and not silent:
            warnings.append(NOTE_NOISY)
        analysis.update(
            {"pauses": [list(p) for p in pauses], "absorbed": absorbed, "pause_source": source}
        )
        analysis["loudness"] = None if silent else media.measure_loudness(clip)
    else:
        warnings.append(NOTE_NO_AUDIO)

    say("Finding the speaker...")
    analysis["face"] = faces.analyse(clip, info["duration"])
    if info["hdr"]:
        warnings.append(
            "This is an HDR recording. It will be converted to standard colour on render."
        )
    kept_fixes = []
    for item in old_fixes:
        updated = wordlib.apply_fix(words, item["find"], item["replace"])
        if updated is None:
            say(f'An earlier correction no longer applies: "{item["find"]}" was not heard.')
        else:
            words = updated
            kept_fixes.append(item)
            say(f'Kept your earlier correction: "{item["find"]}" -> "{item["replace"]}"')
    analysis["warnings"] = warnings
    media.write_json(work / "analysis.json", analysis)
    media.write_json(
        work / "transcript.json",
        {
            "language": language_found,
            "model": model if transcript else "none",
            "asked": {"language": language, "vocab": vocab},
            "words": words,
            "fixes": kept_fixes,
        },
    )
    return work


def describe(work: Path) -> str:
    """Human and agent readable summary of a prepared clip."""
    analysis, transcript = _load_work(work)
    info, face, words = analysis["probe"], analysis.get("face", {}), transcript["words"]
    framing = plan.layout.choose_framing(info["width"], info["height"], face)
    shape = {
        "full": "already vertical",
        "crop": "cropped around the speaker" if face.get("found") else "centre crop",
        "fit": "whole picture over a blurred background",
    }[framing["mode"]]
    lines = [
        f"Clip      {Path(info['path']).name}  {info['width']}x{info['height']}  "
        f"{info['duration']:.1f}s  {info['fps']:g} fps" + ("  HDR" if info["hdr"] else ""),
        "Speaker   "
        + (
            f"face found in {face['seen']} of {face['sampled']} sampled frames"
            if face.get("found")
            else "no face found"
        )
        + f"; framing: {shape}",
    ]
    if analysis.get("levels"):
        lv = analysis["levels"]
        long_pauses = [p for p in analysis["pauses"] if p[1] - p[0] > plan.DEFAULTS["max_pause"]]
        long_total = sum(b - a for a, b in long_pauses)
        lines.append(
            f"Audio     voice {lv['speech_db']:.0f} dB, background {lv['noise_db']:.0f} dB; "
            f"{len(long_pauses)} long pauses ({long_total:.1f}s) will be tightened"
        )
    lines.append(f"Words     {len(words)} ({transcript.get('language', 'unknown')})")
    for note in analysis.get("warnings", []):
        lines.append(f"Note      {note}")
    if not words:
        return "\n".join(lines)

    sents = wordlib.sentences(words)
    retakes = set(wordlib.possible_retakes(sents))
    english = str(transcript.get("language") or "en").lower().startswith("en")
    if not english:
        lines.append("Note      Fillers such as um are only removed from English speech.")
    lines += ["", "Transcript (source times). Read it before rendering:"]
    for s in sents:
        notes = []
        fillers = [
            w["text"]
            for w in words[s["first"] : s["last"] + 1]
            if english and wordlib.is_filler(w["text"])
        ]
        if fillers:
            notes.append("filler removed: " + " ".join(fillers))
        if s["n"] in retakes:
            notes.append(f"looks like an earlier take of {s['n'] + 1}")
        tail = f"   <- {'; '.join(notes)}" if notes else ""
        lines.append(f"  {s['n']:>2}  {_clock(s['start'])}-{_clock(s['end'])}  {s['text']}{tail}")
    folder = shlex.quote(str(work))
    lines += [
        "",
        "Next (a line can be given by its number above, or by its words):",
        f'  reel.py fix {folder} --replace "misheard words=>correct words"     (only if needed)',
        f'  reel.py render {folder} --title "..." [--hook 4] [--drop 1] [--drop "words to cut"]',
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- fix


def fix(work: Path, replacements: list[str]) -> list[str]:
    _analysis, transcript = _load_work(work)
    words = transcript["words"]
    done: list[str] = []
    for item in replacements:
        if "=>" not in item:
            raise UserError(f'Write replacements as "heard=>correct". Got: {item}')
        find, replace = (part.strip() for part in item.split("=>", 1))
        updated = wordlib.apply_fix(words, find, replace)
        if updated is None:
            raise UserError(
                f'"{find}" is not in the transcript. Copy the words exactly as printed.'
            )
        words = updated
        transcript.setdefault("fixes", []).append({"find": find, "replace": replace})
        done.append(f'"{find}" -> "{replace}"')
    transcript["words"] = words
    media.write_json(work / "transcript.json", transcript)
    return done


# ---------------------------------------------------------------- render


OVERLAY_HELP = (
    'Write overlays as "file@spoken phrase", "file@5" for line 5 of the transcript, or '
    '"file@12.5s" for a time in the clip.'
)


def _overlay_tail(parts: list[str], item: dict[str, Any]) -> list[str]:
    """Take the optional seconds and mode off the right-hand end, in either order."""
    parts = list(parts)
    for _ in range(2):
        if len(parts) < 2:
            break
        if "mode" not in item and parts[-1] in ("full", "card"):
            item["mode"] = parts.pop()
            continue
        if "seconds" not in item:
            try:  # 3 or 3s
                item["seconds"] = float(parts[-1].lower().removesuffix("s"))
            except ValueError:
                break
            parts.pop()
    return parts


def _parse_overlay(text: str) -> dict[str, Any]:
    """FILE@ANCHOR[@SECONDS][@MODE].

    ANCHOR is a spoken phrase, a line number from the transcript, or a time such as 12.5s.
    A file name may hold an "@" of its own (shot@2x.png): when a file of that name exists
    it wins, and otherwise the text is read from the right.
    """
    parts = [p.strip() for p in str(text).split("@")]
    for k in range(len(parts) - 1, 0, -1):  # the longest leading part that is a real file
        name = "@".join(parts[:k])
        if name and Path(name).expanduser().is_file():
            item: dict[str, Any] = {}
            anchor = "@".join(_overlay_tail(parts[k:], item)).strip()
            if not anchor:
                raise UserError(f"{OVERLAY_HELP} Got: {text}")
            return {"file": name, "at": anchor, **item}
    item = {}
    rest = [parts[0], *_overlay_tail(parts[1:], item)] if len(parts) > 2 else parts
    if len(rest) < 2 or not rest[-1] or not "@".join(rest[:-1]).strip():
        raise UserError(f"{OVERLAY_HELP} Got: {text}")
    return {"file": "@".join(rest[:-1]), "at": rest[-1], **item}


def _edit_from_args(args: argparse.Namespace) -> dict[str, Any]:
    edit: dict[str, Any] = {}
    if args.edit:
        try:
            loaded = media.read_json(Path(args.edit).expanduser())
        except OSError as exc:
            raise UserError(f"Could not read {args.edit}: {exc.strerror or exc}") from exc
        if not isinstance(loaded, dict):
            raise UserError(f'{args.edit} must hold named options, such as {{"title": "..."}}.')
        edit.update(loaded)
    for key in ("drop", "zooms", "overlays", "variants"):  # one item may be given bare
        if key in edit and not isinstance(edit[key], list):
            edit[key] = [edit[key]]
    edit["overlays"] = [
        _parse_overlay(o) if isinstance(o, str) else o for o in edit.get("overlays", [])
    ]
    flags = {
        "title": args.title,
        "hook": args.hook,
        "style": args.style,
        "framing": args.framing,
        "title_seconds": args.title_seconds,
        "max_pause": args.max_pause,
        "pause": args.pause,
        "font": args.font,
    }
    edit.update({k: v for k, v in flags.items() if v is not None})
    if args.drop:
        edit["drop"] = list(edit.get("drop", [])) + args.drop
    if args.zoom:
        edit["zooms"] = list(edit.get("zooms", [])) + args.zoom
    if args.overlay:
        edit["overlays"] += [_parse_overlay(o) for o in args.overlay]
    if not edit["overlays"]:
        del edit["overlays"]
    if args.no_captions:
        edit["captions"] = False
    if args.highlight:
        edit["highlight"] = True
    if args.no_highlight:
        edit["highlight"] = False
    if args.keep_fillers:
        edit["keep_fillers"] = True
    if args.punch_cuts:
        edit["punch_cuts"] = True
    if args.no_loudness:
        edit["loudness"] = False
    return edit


def _variants(args: argparse.Namespace, edit: dict[str, Any]) -> list[dict[str, Any]]:
    variants = []
    for item in edit.pop("variants", []) or []:
        if not isinstance(item, dict) or not set(item) <= {"hook", "title"}:
            raise UserError('Each variant must look like {"hook": "...", "title": "..."}.')
        variants.append(item)
    for text in args.variant or []:
        hook, _, title = text.partition("::")
        variants.append({"hook": hook.strip() or None, "title": title.strip() or None})
    return variants


def render_one(
    work: Path, edit: dict[str, Any], out_path: Path, *, pop: bool, listen: bool = False
) -> dict[str, Any]:
    analysis, transcript = _load_work(work)
    clip = Path(str(analysis.get("probe", {}).get("path", "")))
    if clip.is_file() and analysis.get("stamp") and list(analysis["stamp"]) != _stamp(clip):
        raise UserError(
            f"{clip} has changed since this work folder was prepared. Run `reel.py prepare` "
            "on it again."
        )
    built = plan.build_plan(
        analysis, transcript["words"], edit, _envelope(work), transcript.get("language")
    )
    manifest = render.render(built, work, out_path, pop=pop)
    folder = render.render_dir(work, out_path)
    report = check.run(out_path, manifest, folder / "layers")
    if listen:
        report = _listen(report, out_path, built, transcript)
    media.write_json(folder / "check.json", report)
    return report


def _listen(report: dict[str, Any], video: Path, built: dict[str, Any], transcript: dict[str, Any]):
    language = transcript.get("language")
    model = transcript.get("model")
    sync = check.caption_sync(
        video,
        built,
        model_name=model if model not in (None, "none", "scripted") else speech.DEFAULT_MODEL,
        language=None if language in (None, "unknown") else language,
    )
    return check.add_sync(report, sync)


def _find_manifest(video: Path, work: Path | None) -> Path:
    """The manifest of the render that made `video`."""
    roots = (
        [work]
        if work
        else sorted((Path.cwd() / "reel-work").glob("*"))
        + sorted((video.parent / "reel-work").glob("*"))
    )
    for root in roots:
        candidate = root / "renders" / video.stem / "manifest.json"
        if candidate.is_file() and Path(media.read_json(candidate)["output"]).resolve() == video:
            return candidate
    raise UserError(
        f"No render record found for {video.name}. Pass --work with the work folder that made it "
        "(by default ./reel-work/<clip name>)."
    )


# ---------------------------------------------------------------- sheet


def contact_sheet(video: Path, out: Path, count: int = 6, work: Path | None = None) -> Path:
    """Save one picture of frames from across a video, to look at an edit without playing it.

    Shows the first frame, then frames spread through the video. When the render record
    is found, the middle of each overlay is included so every overlay can be seen.
    """
    from PIL import Image, ImageDraw

    info = media.probe(video)
    total = float(info["duration"])
    times = [0.0] + [total * k / count for k in range(1, count)]
    try:
        shown = media.read_json(_find_manifest(video, work))["plan"].get("overlays", [])
    except UserError:
        shown = []
    free = list(range(1, count))  # the first frame always stays
    for item in shown[: count - 1]:
        middle = (float(item["start"]) + float(item["end"])) / 2
        nearest = min(free, key=lambda k: abs(times[k] - middle))
        times[nearest] = middle
        free.remove(nearest)
    times = sorted(min(t, max(0.0, total - 0.05)) for t in times)

    tile_w, gap, label_h = 360, 12, 40
    tile_h = round(tile_w * info["height"] / info["width"])
    sheet = Image.new(
        "RGB", (count * tile_w + (count + 1) * gap, tile_h + gap + label_h), (18, 18, 22)
    )
    pen = ImageDraw.Draw(sheet)
    font = draw.pick_font(draw.STYLES["clean"]["caption"], 22, "0123456789")[0]
    for k, at in enumerate(times):
        left = gap + k * (tile_w + gap)
        sheet.paste(media.grab_frame(video, at).resize((tile_w, tile_h)), (left, gap))
        pen.text(
            (left + tile_w // 2, gap + tile_h + label_h // 2),
            _clock(at),
            font=font,
            fill=(210, 210, 216),
            anchor="mm",
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


# ---------------------------------------------------------------- doctor


def doctor(fix_it: bool, model: str | None) -> bool:
    import importlib.util
    import shutil

    model = model or speech.DEFAULT_MODEL

    rows: list[tuple[bool, str, str]] = []

    def row(ok: bool, name: str, detail: str) -> None:
        rows.append((ok, name, detail))

    row(sys.version_info >= (3, 10), "Python 3.10+", sys.version.split()[0])
    install_ffmpeg = (
        "macOS: brew install ffmpeg | Linux: sudo apt-get install -y ffmpeg | "
        "Windows: winget install ffmpeg"
    )
    for tool in ("ffmpeg", "ffprobe"):
        row(bool(shutil.which(tool)), tool, "found" if shutil.which(tool) else install_ffmpeg)
    python = shlex.quote(sys.executable)
    lacking: list[str] = []
    for module, pip_name in (
        ("PIL", "pillow"),
        ("numpy", "numpy"),
        ("onnxruntime", "onnxruntime"),
        ("faster_whisper", "faster-whisper"),
    ):
        present = importlib.util.find_spec(module) is not None
        if not present:
            lacking.append(pip_name)
        row(present, pip_name, "installed" if present else "missing (install command below)")
    row(
        all(
            (draw.FONT_DIR / n).is_file()
            for n in ("Montserrat.ttf", "ArchivoBlack-Regular.ttf", "Anton-Regular.ttf")
        ),
        "bundled fonts",
        str(draw.FONT_DIR),
    )
    row(faces.MODEL_PATH.is_file(), "face detector", faces.MODEL_PATH.name)

    ready = all(ok for ok, _, _ in rows)
    if ready:
        try:
            speech.load_model(model, allow_download=fix_it)
            row(True, f"speech model '{model}'", "on this machine")
        except speech.SpeechError as exc:
            row(False, f"speech model '{model}'", str(exc))
    if all(ok for ok, _, _ in rows):
        try:
            row(True, "end-to-end test", _smoke_test(model))
        except Exception as exc:  # report any failure in plain words
            row(False, "end-to-end test", f"{type(exc).__name__}: {exc}")

    print(f"reel-editor {VERSION} doctor")
    width = max(len(name) for _, name, _ in rows)
    for ok, name, detail in rows:
        print(f"  {'[ ok ]' if ok else '[FAIL]'} {name.ljust(width)}  {detail}")
    ok = all(good for good, _, _ in rows)
    if lacking:
        packages = " ".join(lacking)
        print(f"Install the missing packages with:\n  {python} -m pip install {packages}")
        print(
            "If pip refuses because this Python is managed by the system, use a virtual "
            "environment instead:\n"
            f"  python3 -m venv ~/.reel-venv && ~/.reel-venv/bin/pip install {packages}\n"
            "  then run reel.py with ~/.reel-venv/bin/python"
        )
    print(
        "Ready."
        if ok
        else "Not ready. Fix the lines marked [FAIL] and run doctor again"
        + ("." if fix_it else " (add --fix to download the speech model).")
    )
    return ok


def _smoke_test(model: str) -> str:
    """Make a two-second clip, run every stage on it, and check a video comes out."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        clip = root / "probe.mp4"
        media.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=1280x720:rate=30:duration=2",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=220:duration=2",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(clip),
            ],
            what="test clip",
        )
        started = time.time()
        work = prepare(clip, root / "work", model=model, language="en", vocab=None, quiet=True)
        out = root / "out.mp4"
        report = render_one(work, {"title": "Test title"}, out, pop=True)
        if not out.is_file() or any(
            i["name"] in ("Format", "Title") and i["level"] == check.FAIL for i in report["items"]
        ):
            raise RuntimeError("the test render did not produce a valid video")
        return f"a test clip was prepared, rendered and checked in {time.time() - started:.0f}s"


# ---------------------------------------------------------------- cli


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reel.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)

    doc = sub.add_parser("doctor", help="check this machine and run a short end-to-end test")
    doc.add_argument(
        "--fix", action="store_true", help="download the speech model if it is missing"
    )
    doc.add_argument("--model", help="speech model size to check or download (default: small)")

    def speech_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--work", help="work folder (default: ./reel-work/<clip name>)")
        p.add_argument("--model", help="speech model size (default: small)")
        p.add_argument("--language", help="language code such as en; omit to detect")
        p.add_argument("--vocab", help="names and terms the speaker uses, to help spell them right")

    prep = sub.add_parser("prepare", help="transcribe and analyse a clip; prints the transcript")
    prep.add_argument("clip")
    speech_args(prep)

    show = sub.add_parser("transcript", help="print the transcript of a prepared clip again")
    show.add_argument("work")

    fx = sub.add_parser("fix", help="correct misheard words in the transcript")
    fx.add_argument("work")
    fx.add_argument("--replace", action="append", required=True, metavar='"heard=>correct"')

    rd = sub.add_parser("render", help="make the finished video and check it")
    rd.add_argument("target", help="a video file or a prepared work folder")
    speech_args(rd)
    rd.add_argument("--out", help="output file (default: ./<clip name>-reel.mp4)")
    rd.add_argument("--edit", help="JSON file of edit choices (same names as the flags)")
    rd.add_argument("--title", help="on-screen title for the opening seconds")
    rd.add_argument(
        "--title-seconds",
        type=float,
        help="how long the title stays: at least 1, or 0 for the whole video (default 4)",
    )
    rd.add_argument(
        "--hook",
        metavar="LINE",
        help="the line to open with, by its number in the transcript or by its words",
    )
    rd.add_argument(
        "--drop",
        action="append",
        metavar="LINE",
        help="a line to cut, by number (4 or 4-6) or by its words (repeatable)",
    )
    rd.add_argument(
        "--style", choices=sorted(draw.STYLES), help="caption and title look (default: clean)"
    )
    rd.add_argument("--highlight", action="store_true", help="colour each word as it is spoken")
    rd.add_argument("--no-highlight", action="store_true", help="do not colour the spoken word")
    rd.add_argument("--no-captions", action="store_true", help="leave captions out")
    rd.add_argument(
        "--overlay",
        action="append",
        metavar="FILE@PHRASE",
        help='picture or clip shown while a phrase is spoken: "chart.png@three packages". '
        'A line number ("chart.png@5") or a time ("chart.png@12.5s") also works',
    )
    rd.add_argument(
        "--zoom",
        action="append",
        metavar="PHRASE",
        help="punch in while this phrase is spoken (repeatable)",
    )
    rd.add_argument(
        "--punch-cuts", action="store_true", help="alternate a slight zoom on every cut"
    )
    rd.add_argument(
        "--variant",
        action="append",
        metavar='"HOOK :: TITLE"',
        help="render an extra version with this hook and title (repeatable)",
    )
    rd.add_argument(
        "--framing",
        choices=["auto", "crop", "fit"],
        help="crop around the speaker, or fit the whole picture over a blurred copy of itself",
    )
    rd.add_argument(
        "--max-pause",
        type=float,
        help="pauses up to this many seconds are left alone (default 0.45)",
    )
    rd.add_argument(
        "--pause", type=float, help="longer pauses are shortened to this (default 0.25)"
    )
    rd.add_argument("--keep-fillers", action="store_true", help="keep um and uh")
    rd.add_argument(
        "--no-loudness", action="store_true", help="apply no levelling, filter or limiter"
    )
    rd.add_argument("--no-motion", action="store_true", help="captions appear without the pop-in")
    rd.add_argument("--font", help="path to a .ttf or .otf to use instead of the bundled fonts")
    rd.add_argument(
        "--listen",
        action="store_true",
        help="also listen to the finished video and measure caption timing against the speech",
    )

    sh = sub.add_parser("sheet", help="save one picture of frames from across a finished video")
    sh.add_argument("video")
    sh.add_argument("--out", help="picture to write (default: <video name>-frames.png beside it)")
    sh.add_argument("--work", help="work folder that rendered it, to include every overlay")

    ck = sub.add_parser("check", help="re-run the edit check on a rendered video")
    ck.add_argument("video")
    ck.add_argument(
        "--work", help="work folder that rendered it (default: found under ./reel-work)"
    )
    ck.add_argument(
        "--listen",
        action="store_true",
        help="also listen to the video and measure caption timing against the speech",
    )
    ck.add_argument("--json", action="store_true", help="print the report as JSON")
    return parser


def _speech_options(args: argparse.Namespace, heard: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Whether the speech options asked for now match the transcript, and the full set to use.

    An option that is not given keeps the value the transcript was made with, so adding
    --vocab does not quietly undo an earlier --language.
    """
    asked = heard.get("asked", {})
    earlier_model = heard.get("model")
    same = (
        (args.model is None or args.model == earlier_model)
        and (args.language is None or args.language == asked.get("language"))
        and (args.vocab is None or args.vocab == asked.get("vocab"))
    )
    options = {
        "model": args.model
        or (earlier_model if earlier_model not in ("none", "scripted") else None),
        "language": args.language if args.language is not None else asked.get("language"),
        "vocab": args.vocab if args.vocab is not None else asked.get("vocab"),
    }
    return same, options


def _resolve_target(args: argparse.Namespace) -> Path:
    target = Path(args.target).expanduser().resolve()
    if target.is_dir():
        if args.model is None and args.language is None and args.vocab is None:
            return target
        _analysis, heard = _load_work(target)
        same, options = _speech_options(args, heard)
        if same:
            return target
        clip = Path(str(_analysis.get("probe", {}).get("path", "")))
        if clip.is_file() and _analysis.get("stamp") == _stamp(clip):
            print(f"{clip.name} is being prepared again (the speech options are different).")
            prepare(clip, target, **options)
        else:
            print(
                "Note: --model, --language and --vocab were not applied, because the clip this "
                "folder was prepared from has moved or changed. Run `reel.py prepare CLIP` "
                "with them instead."
            )
        return target
    if not target.is_file():
        raise UserError(f"{target} does not exist. {VIDEO_HINT}")
    work = _work_dir(target, args.work)
    options = {"model": args.model, "language": args.language, "vocab": args.vocab}
    if (work / "analysis.json").is_file() and (work / "transcript.json").is_file():
        try:
            saved = media.read_json(work / "analysis.json")
            heard = media.read_json(work / "transcript.json")
        except ValueError:
            saved, heard = None, {}  # a damaged work folder is simply prepared again
        same_clip = saved is None or saved.get("stamp") == _stamp(target)
        same_tool = saved is not None and saved.get("version") == ANALYSIS_VERSION
        same_speech, kept = _speech_options(args, heard)
        if saved is not None and same_clip and same_tool and same_speech:
            return work
        if same_clip:
            options = kept
        why = (
            "its work folder was damaged" if saved is None
            else "the clip has changed" if not same_clip
            else "this tool has changed" if not same_tool
            else "the speech options are different"
        )  # fmt: skip
        print(f"{target.name} is being prepared again ({why}).")
    prepare(target, work, **options)
    return work


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "doctor":
            return 0 if doctor(args.fix, args.model) else 1

        if args.command == "prepare":
            clip = Path(args.clip).expanduser().resolve()
            if not clip.is_file():
                raise UserError(f"{clip} does not exist.")
            work = prepare(
                clip,
                _work_dir(clip, args.work),
                model=args.model,
                language=args.language,
                vocab=args.vocab,
            )
            print()
            print(describe(work))
            return 0

        if args.command == "transcript":
            print(describe(Path(args.work).expanduser().resolve()))
            return 0

        if args.command == "fix":
            work = Path(args.work).expanduser().resolve()
            for line in fix(work, args.replace):
                print(f"Fixed {line}")
            return 0

        if args.command == "render":
            work = _resolve_target(args)
            edit = _edit_from_args(args)
            variants = _variants(args, edit)
            analysis, _ = _load_work(work)
            stem = Path(analysis["probe"]["path"]).stem
            out = (
                Path(args.out).expanduser().resolve()
                if args.out
                else Path.cwd() / f"{stem}-reel.mp4"
            )
            if out.suffix.lower() != ".mp4":
                raise UserError("The output file name must end in .mp4.")
            jobs = [(out, edit)]
            for n, variant in enumerate(variants, start=2):
                jobs.append(
                    (
                        out.with_name(f"{out.stem}-v{n}{out.suffix}"),
                        {**edit, **{k: v for k, v in variant.items() if v}},
                    )
                )
            worst = "ok"
            for path, choices in jobs:
                started = time.time()
                report = render_one(work, choices, path, pop=not args.no_motion, listen=args.listen)
                print(check.format_report(report))
                print(f"Saved {path}  ({time.time() - started:.0f}s)\n")
                worst = max(worst, report["verdict"], key=["ok", "look", "fail"].index)
            return 0 if worst != "fail" else 2

        if args.command == "sheet":
            video = Path(args.video).expanduser().resolve()
            if not video.is_file():
                raise UserError(f"{video} does not exist.")
            out = (
                Path(args.out).expanduser().resolve()
                if args.out
                else video.with_name(f"{video.stem}-frames.png")
            )
            work = Path(args.work).expanduser().resolve() if args.work else None
            print(f"Saved {contact_sheet(video, out, work=work)}")
            return 0

        if args.command == "check":
            video = Path(args.video).expanduser().resolve()
            if not video.is_file():
                raise UserError(f"{video} does not exist.")
            work = Path(args.work).expanduser().resolve() if args.work else None
            manifest_path = _find_manifest(video, work)
            manifest = media.read_json(manifest_path)
            report = check.run(video, manifest, manifest_path.parent / "layers")
            if args.listen:
                _analysis, transcript = _load_work(manifest_path.parent.parent.parent)
                report = _listen(report, video, manifest["plan"], transcript)
            print(json.dumps(report, indent=2) if args.json else check.format_report(report))
            return 0 if report["verdict"] != "fail" else 2
    except (UserError, media.MediaError, speech.SpeechError, ValueError) as exc:
        if os.environ.get("REEL_DEBUG"):
            raise
        print(f"reel.py: {exc}", file=sys.stderr)
        return 1
    except ModuleNotFoundError as exc:
        if os.environ.get("REEL_DEBUG"):
            raise
        print(
            f"reel.py: the Python package '{exc.name}' is missing. Run `reel.py doctor` for the "
            "install command.",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:  # never show a traceback to someone editing a video
        if os.environ.get("REEL_DEBUG"):
            raise
        print(
            f"reel.py: something went wrong that this tool did not expect ({type(exc).__name__}: "
            f"{exc}). Run it again with REEL_DEBUG=1 set to see the details, and please report it.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
