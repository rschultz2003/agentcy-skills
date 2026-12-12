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
    background: tuple[int, int, int] = (86, 108, 128),
):
    """A drawn head and shoulders that the bundled face detector recognises."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (width, height), background)
    d = ImageDraw.Draw(image)
    x, y, r = int(cx * width), int(cy * height), int(120 * scale)
    skin, hair = (226, 182, 150), (58, 40, 30)
    d.rectangle([x - int(1.5 * r), y + int(1.15 * r), x + int(1.5 * r), height], fill=(52, 72, 110))
    d.rectangle(
        [x - int(0.32 * r), y + int(0.8 * r), x + int(0.32 * r), y + int(1.3 * r)],
        fill=(214, 170, 140),
    )
    d.ellipse(
        [x - int(0.88 * r), y - int(1.18 * r), x + int(0.88 * r), y + int(1.12 * r)], fill=skin
    )
    d.pieslice(
        [x - int(0.95 * r), y - int(1.32 * r), x + int(0.95 * r), y + int(0.2 * r)],
        180,
        360,
        fill=hair,
    )
    for side in (-1, 1):
        ex, ey = x + side * int(0.36 * r), y - int(0.12 * r)
        d.ellipse(
            [ex - int(0.17 * r), ey - int(0.1 * r), ex + int(0.17 * r), ey + int(0.1 * r)],
            fill=(250, 250, 250),
        )
        d.ellipse(
            [ex - int(0.075 * r), ey - int(0.085 * r), ex + int(0.075 * r), ey + int(0.085 * r)],
            fill=(40, 30, 24),
        )
        d.line(
            [ex - int(0.2 * r), ey - int(0.26 * r), ex + int(0.2 * r), ey - int(0.3 * r)],
            fill=hair,
            width=max(2, int(0.06 * r)),
        )
    d.polygon(
        [
            (x, y + int(0.02 * r)),
            (x - int(0.11 * r), y + int(0.36 * r)),
            (x + int(0.11 * r), y + int(0.36 * r)),
        ],
        fill=(204, 158, 128),
    )
    d.arc(
        [x - int(0.34 * r), y + int(0.36 * r), x + int(0.34 * r), y + int(0.74 * r)],
        20,
        160,
        fill=(150, 60, 60),
        width=max(3, int(0.07 * r)),
    )
    return image
