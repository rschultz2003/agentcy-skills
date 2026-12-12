#!/usr/bin/env python3
"""Make the pictures in the README from a real run of reel-editor.

    python3 scripts/make_demo.py            writes docs/before-after.png, docs/styles.png
                                            and docs/demo.gif

The clip is generated here: a drawn presenter standing off-centre in a wide frame, with
shaped noise where the words fall. Finding the speaker, measuring the pauses, planning
the cuts, drawing the text and rendering are all the tool's own work. The one thing that
is scripted is the transcript, because a drawing has no voice to recognise.

Needs ffmpeg, numpy, Pillow and onnxruntime. No recorded media is used or written.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "skills" / "reel-editor" / "scripts"))

import reel  # noqa: E402
from reel_lib import draw, media  # noqa: E402

from tests import reel_fixtures as fx  # noqa: E402

DOCS = REPO_ROOT / "docs"
SCRIPT = [
    ("Um, so, hey everyone, welcome back.", 1.6),
    ("Most freelancers charge by the hour, and that is a mistake.", 1.5),
    ("I doubled my income the month I stopped billing hourly.", 1.7),
    ("Here is exactly how I did it.", 1.3),
    ("First, I priced the outcome, not the time.", 1.6),
    ("Second, I offered three packages instead of one quote.", 1.4),
    ("You do not need more clients. You need better pricing.", 1.0),
]  # (sentence, seconds of silence after it)
HOOK = "I doubled my income the month I stopped billing hourly"
EDIT = {
    "title": "Stop billing by the hour",
    "hook": HOOK,
    "drop": ["so, hey everyone, welcome back"],
    "zooms": ["that is a mistake"],
}
BACKDROP, INK, MUTED = (16, 19, 24), (240, 242, 246), (150, 158, 170)


def _scripted_clip(folder: Path) -> tuple[Path, list[dict]]:
    """The wide source clip and the transcript that goes with it."""
    import numpy as np

    parts: list[tuple[str, float]] = [("quiet", 0.9)]
    words: list[dict] = []
    cursor = 0.9
    for sentence, gap in SCRIPT:
        tokens = sentence.split()
        length = 0.34 * len(tokens)
        weights = [len(t) + 2 for t in tokens]
        at = cursor
        for token, weight in zip(tokens, weights):
            span = length * weight / sum(weights)
            words.append({"text": token, "start": round(at, 3), "end": round(at + span * 0.92, 3)})
            at += span
        parts += [("talk", length), ("quiet", gap)]
        cursor += length + gap
    samples = fx.speech_like(parts, noise_db=-52.0)
    wav = folder / "talk.wav"
    with wave.open(str(wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(fx.RATE)
        handle.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    still = folder / "presenter.png"
    fx.cartoon_speaker(1920, 1080, cx=0.7, cy=0.43, scale=1.15).save(still)
    clip = folder / "talk.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-framerate", "30",
         "-t", f"{cursor:.3f}", "-i", str(still), "-i", str(wav), "-c:v", "libx264",
         "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(clip)],
        check=True,
    )  # fmt: skip
    return clip, words


def _chart(path: Path) -> Path:
    """A simple picture to use as an overlay: three price packages."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (1600, 1000), (247, 246, 242))
    pen = ImageDraw.Draw(image)
    head = draw.pick_font(draw.STYLES["clean"]["title"], 78, "Three packages")[0]
    body = draw.pick_font(draw.STYLES["boxed"]["caption"], 50, "Starter")[0]
    pen.text((110, 90), "Three packages", font=head, fill=(22, 26, 34))
    for n, (name, price, colour) in enumerate(
        [("Starter", "$900", (148, 163, 184)), ("Standard", "$2,400", (37, 150, 104)),
         ("Complete", "$5,000", (148, 163, 184))]
    ):  # fmt: skip
        left = 110 + n * 480
        pen.rounded_rectangle([left, 300, left + 420, 860], radius=36, fill=colour)
        pen.text((left + 210, 520), name, font=body, fill=(255, 255, 255), anchor="mm")
        pen.text((left + 210, 640), price, font=head, fill=(255, 255, 255), anchor="mm")
    image.save(path)
    return path


def _rounded(frame, size: tuple[int, int], radius: int):
    from PIL import Image, ImageDraw

    tile = frame.resize(size)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255
    )
    return tile, mask


def _label(pen, xy, text: str, size: int, fill, anchor: str = "la") -> None:
    font = draw.pick_font(draw.STYLES["clean"]["caption"], size, text)[0]
    pen.text(xy, text, font=font, fill=fill, anchor=anchor)


def _time_of(plan: dict, phrase: str) -> float:
    """Middle of the caption that starts with `phrase` in the finished video."""
    cue = next(c for c in plan["cues"] if c["text"].lower().startswith(phrase.lower()))
    return (cue["start"] + cue["end"]) / 2


def main() -> int:
    from PIL import Image, ImageDraw

    DOCS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        clip, words = _scripted_clip(root)
        work = root / "work"
        reel.prepare(
            clip, work, model="small", language="en", vocab=None, transcript=False, quiet=True
        )
        media.write_json(
            work / "transcript.json",
            {"language": "en", "model": "scripted", "words": words, "fixes": []},
        )
        chart = _chart(root / "packages.png")
        overlay = [
            {"file": str(chart), "at": "three packages instead of one quote", "seconds": 2.6}
        ]

        plans, outs = {}, {}
        for style in ("clean", "punch", "boxed"):
            outs[style] = root / f"{style}.mp4"
            report = reel.render_one(
                work, {**EDIT, "style": style, "overlays": overlay}, outs[style], pop=True
            )
            print(f"--- {style}")
            print(reel.check.format_report(report))
            plans[style] = media.read_json(work / "renders" / style / "manifest.json")["plan"]

        source = media.probe(clip)
        plan = plans["clean"]
        shown = plan["overlays"][0]

        # 1. before and after
        sheet = Image.new("RGB", (2000, 860), BACKDROP)
        pen = ImageDraw.Draw(sheet)
        _label(pen, (80, 60), "Raw clip", 44, INK)
        _label(
            pen, (80, 116), f"{source['duration']:.0f} seconds, wide, pauses and an um", 28, MUTED
        )
        raw, mask = _rounded(media.grab_frame(clip, 2.0), (800, 450), 22)
        sheet.paste(raw, (80, 215), mask)
        pen.line([(925, 440), (1005, 440)], fill=MUTED, width=6)
        pen.polygon([(1005, 420), (1041, 440), (1005, 460)], fill=MUTED)
        _label(pen, (1090, 60), "Finished video", 44, INK)
        _label(pen, (1090, 116), f"{plan['duration']:.0f} seconds, vertical, pauses cut", 28, MUTED)
        moments = [
            (0.5, "Strongest line first"),
            (_time_of(plan, "First"), "Captions under the speaker"),
            ((shown["start"] + shown["end"]) / 2, "Your pictures on cue"),
        ]
        for n, (at, text) in enumerate(moments):
            tile, mask = _rounded(media.grab_frame(outs["clean"], at), (270, 480), 26)
            left = 1090 + n * 300
            sheet.paste(tile, (left, 200), mask)
            _label(pen, (left + 135, 720), text, 20, MUTED, "ma")
        _label(
            pen,
            (80, 800),
            "Generated demo: a drawn presenter and a scripted transcript. "
            "The frames are real output of reel-editor.",
            22,
            MUTED,
        )
        sheet.save(DOCS / "before-after.png")

        # 2. the three looks, same moment
        looks = Image.new("RGB", (1320, 800), BACKDROP)
        pen = ImageDraw.Draw(looks)
        for n, style in enumerate(("clean", "punch", "boxed")):
            tile, mask = _rounded(media.grab_frame(outs[style], 0.7), (360, 640), 30)
            left = 60 + n * 420
            looks.paste(tile, (left, 40), mask)
            _label(pen, (left + 180, 700), style, 30, INK, "ma")
        _label(
            pen,
            (660, 762),
            "Generated demo: a drawn presenter and a scripted transcript.",
            20,
            MUTED,
            "ma",
        )
        looks.save(DOCS / "styles.png")

        # 3. a short moving sample, with the same disclosure under it
        strip = Image.new("RGB", (300, 46), BACKDROP)
        pen = ImageDraw.Draw(strip)
        _label(pen, (150, 8), "Generated demo: a drawn presenter", 12, MUTED, "ma")
        _label(pen, (150, 25), "and a scripted transcript.", 12, MUTED, "ma")
        strip.save(root / "strip.png")
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-t", "9",
             "-i", str(outs["punch"]), "-i", str(root / "strip.png"),
             "-filter_complex",
             "[0:v]fps=12,scale=300:534:flags=lanczos[v];[v][1:v]vstack,split[a][b];"
             "[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
             str(DOCS / "demo.gif")],
            check=True,
        )  # fmt: skip
    for name in ("before-after.png", "styles.png", "demo.gif"):
        print(f"wrote docs/{name}  {(DOCS / name).stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
