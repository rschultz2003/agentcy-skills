"""Shared helpers for the reel-editor tests. Everything here is generated in code.

No recorded media is used anywhere in the tests: the speaker is a drawing and the
"speech" is shaped noise, so the repository carries no third-party footage.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "reel-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

REQUIRED_MODULES = {"numpy": "numpy", "PIL": "pillow", "onnxruntime": "onnxruntime"}
MISSING = [
    pip for module, pip in REQUIRED_MODULES.items() if importlib.util.find_spec(module) is None
]
INSTALL_HINT = "python3 -m pip install " + " ".join(REQUIRED_MODULES.values())

RATE = 16000


def word(text: str, start: float, end: float) -> dict[str, Any]:
    return {"text": text, "start": start, "end": end}


def timed_words(sentence: str, start: float, per_word: float = 0.3, gap: float = 0.04):
    """Words laid end to end from `start`. Returns (words, end time)."""
    out, cursor = [], start
    for token in sentence.split():
        out.append(word(token, round(cursor, 3), round(cursor + per_word, 3)))
        cursor += per_word + gap
    return out, round(cursor - gap, 3)


def analysis(
    duration: float,
    pauses: list[tuple[float, float]],
    *,
    width: int = 1080,
    height: int = 1920,
    face: dict[str, Any] | None = None,
    fps: float = 30.0,
):
    """The dictionary `reel.py prepare` writes, with only what the planner reads."""
    return {
        "probe": {
            "path": "/tmp/source.mp4",
            "duration": duration,
            "width": width,
            "height": height,
            "fps": fps,
            "has_audio": True,
            "hdr": False,
        },
        "pauses": [list(p) for p in pauses],
        "absorbed": 0,
        "face": face or {"found": False},
        "loudness": {"lufs": -20.0, "true_peak": -3.0},
        "warnings": [],
    }


def face(
    cx: float = 0.5,
    top: float = 0.25,
    bottom: float = 0.5,
    width: float = 0.14,
    people: int = 1,
    spread: float = 0.01,
) -> dict[str, Any]:
    """A steady face as `faces.summarise` reports it (source frame, 0..1)."""
    return {
        "found": True,
        "sampled": 14,
        "seen": 14,
        "cx": cx,
        "top": top,
        "bottom": bottom,
        "width": width,
        "cx_low": cx - spread,
        "cx_high": cx + spread,
        "people": people,
    }


def speech_like(parts: list[tuple[str, float]], *, noise_db: float | None = None, seed: int = 7):
    """Audio made of voiced stretches and silences, with optional steady background noise.

    `parts` is a list of ("talk" | "quiet", seconds). The voiced stretches have soft
    onsets and a syllable rhythm, like speech, at about -12 dB. Returns float32 samples.
    """
    import numpy as np

    rng = np.random.default_rng(seed)
    chunks = []
    for kind, seconds in parts:
        n = int(round(seconds * RATE))
        if kind == "talk":
            t = np.arange(n) / RATE
            carrier = rng.standard_normal(n)
            carrier = np.convolve(carrier, np.ones(12) / 12.0, mode="same")  # soften the hiss
            rhythm = 0.55 + 0.45 * np.sin(2 * np.pi * 4.0 * t) ** 2
            ramp = np.minimum(1.0, np.minimum(np.arange(n), np.arange(n)[::-1]) / (0.03 * RATE))
            voiced = carrier * rhythm * ramp
            voiced *= 0.25 / (np.sqrt(np.mean(voiced**2)) + 1e-9)
            chunks.append(voiced)
        else:
            chunks.append(np.zeros(n))
    samples = np.concatenate(chunks)
    if noise_db is not None:
        samples = samples + rng.standard_normal(len(samples)) * (10 ** (noise_db / 20.0))
    return np.clip(samples, -1.0, 1.0).astype("float32")


def cartoon_speaker(
    width: int = 1280,
    height: int = 720,
    cx: float = 0.5,
    cy: float = 0.42,
    scale: float = 1.0,
    background: tuple[int, int, int] = (44, 56, 74),
):
    """A drawn presenter in a simple room, which the bundled face detector recognises.

    Drawn at twice the size and reduced, for clean edges.
    """
    from PIL import Image, ImageDraw, ImageFilter

    k = 2
    w, h = width * k, height * k
    image = Image.new("RGB", (w, h), background)
    d = ImageDraw.Draw(image)
    x, y, r = int(cx * w), int(cy * h), int(120 * scale * k)
    lighter = tuple(min(255, c + 16) for c in background)
    darker = tuple(max(0, c - 14) for c in background)

    # room: a soft pool of light behind the head, a shelf with books and a plant
    glow = Image.new("RGB", (w, h), background)
    ImageDraw.Draw(glow).ellipse([x - 4 * r, y - 3 * r, x + 4 * r, y + 3 * r], fill=lighter)
    image.paste(glow.filter(ImageFilter.GaussianBlur(r * 0.9)))
    d = ImageDraw.Draw(image)
    shelf_y = int(0.30 * h)
    side = -1 if cx >= 0.5 else 1  # furniture goes on the roomier side
    sx = x + side * int(4.6 * r)
    d.rectangle(
        [sx - int(1.5 * r), shelf_y, sx + int(1.5 * r), shelf_y + int(0.07 * r)], fill=darker
    )
    for n, (bw, bh, col) in enumerate(
        [
            (0.16, 0.8, (196, 104, 78)),
            (0.13, 0.66, (222, 184, 108)),
            (0.18, 0.74, (88, 134, 150)),
            (0.12, 0.58, (150, 160, 172)),
        ]
    ):
        bx = sx - int(1.3 * r) + int(n * 0.22 * r)
        d.rectangle([bx, shelf_y - int(bh * r), bx + int(bw * r), shelf_y], fill=col)
    px = sx + int(0.75 * r)
    d.rectangle(
        [px - int(0.2 * r), shelf_y - int(0.3 * r), px + int(0.2 * r), shelf_y],
        fill=(214, 206, 192),
    )
    for dx, dy, rad in ((-0.22, -0.62, 0.26), (0.2, -0.7, 0.3), (0.0, -0.95, 0.28)):
        d.ellipse(
            [
                px + int((dx - rad) * r),
                shelf_y + int((dy - rad) * r),
                px + int((dx + rad) * r),
                shelf_y + int((dy + rad) * r),
            ],
            fill=(92, 146, 110),
        )

    skin, shade, hair = (232, 190, 160), (210, 164, 136), (52, 38, 32)
    top = (58, 96, 140)
    # shoulders and top
    d.rounded_rectangle(
        [x - int(1.75 * r), y + int(1.42 * r), x + int(1.75 * r), h + r],
        radius=int(0.7 * r),
        fill=top,
    )
    d.polygon(
        [
            (x - int(0.46 * r), y + int(1.42 * r)),
            (x + int(0.46 * r), y + int(1.42 * r)),
            (x, y + int(1.86 * r)),
        ],
        fill=tuple(max(0, c - 22) for c in top),
    )
    # neck
    d.rounded_rectangle(
        [x - int(0.34 * r), y + int(0.7 * r), x + int(0.34 * r), y + int(1.52 * r)],
        radius=int(0.2 * r),
        fill=shade,
    )
    # ears
    for s in (-1, 1):
        d.ellipse(
            [
                x + s * int(0.86 * r) - int(0.14 * r),
                y - int(0.12 * r),
                x + s * int(0.86 * r) + int(0.14 * r),
                y + int(0.28 * r),
            ],
            fill=shade,
        )
    # head
    d.ellipse(
        [x - int(0.86 * r), y - int(1.12 * r), x + int(0.86 * r), y + int(1.12 * r)], fill=skin
    )
    # hair: a cap over the top of the head with a soft fringe
    d.pieslice(
        [x - int(0.93 * r), y - int(1.3 * r), x + int(0.93 * r), y + int(0.5 * r)],
        180,
        360,
        fill=hair,
    )
    d.ellipse([x - int(0.9 * r), y - int(0.72 * r), x + int(0.2 * r), y - int(0.3 * r)], fill=hair)
    d.ellipse([x - int(0.1 * r), y - int(0.7 * r), x + int(0.9 * r), y - int(0.34 * r)], fill=hair)
    # brows and eyes
    for s in (-1, 1):
        ex, ey = x + s * int(0.36 * r), y - int(0.1 * r)
        d.line(
            [ex - int(0.2 * r), ey - int(0.24 * r), ex + int(0.2 * r), ey - int(0.27 * r)],
            fill=hair,
            width=max(2, int(0.065 * r)),
        )
        d.ellipse(
            [ex - int(0.17 * r), ey - int(0.1 * r), ex + int(0.17 * r), ey + int(0.1 * r)],
            fill=(250, 250, 250),
        )
        d.ellipse(
            [ex - int(0.085 * r), ey - int(0.09 * r), ex + int(0.085 * r), ey + int(0.09 * r)],
            fill=(70, 50, 38),
        )
        d.ellipse(
            [ex - int(0.04 * r), ey - int(0.045 * r), ex + int(0.04 * r), ey + int(0.045 * r)],
            fill=(24, 18, 16),
        )
        d.ellipse(
            [ex + int(0.015 * r), ey - int(0.06 * r), ex + int(0.05 * r), ey - int(0.025 * r)],
            fill=(255, 255, 255),
        )
    # nose and mouth
    d.polygon(
        [
            (x, y + int(0.02 * r)),
            (x - int(0.1 * r), y + int(0.36 * r)),
            (x + int(0.1 * r), y + int(0.36 * r)),
        ],
        fill=shade,
    )
    d.chord(
        [x - int(0.32 * r), y + int(0.34 * r), x + int(0.32 * r), y + int(0.76 * r)],
        15,
        165,
        fill=(150, 62, 62),
    )
    d.chord(
        [x - int(0.25 * r), y + int(0.4 * r), x + int(0.25 * r), y + int(0.6 * r)],
        20,
        160,
        fill=(250, 246, 240),
    )
    return image.resize((width, height), Image.LANCZOS)
