"""Draw titles, caption frames and overlay cards as transparent PNG layers.

Three styles share one drawing routine. Fonts ship with the skill (SIL Open Font
Licence, see assets/fonts), so output looks the same on every machine.
"""

from __future__ import annotations

import functools
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import TARGET_H, TARGET_W, layout

FONT_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"
STRIP_H = 380  # height of the caption layer; its centre sits on the caption centre line
MAX_TEXT_W = TARGET_W - 2 * 84
INK = (12, 12, 16, 255)
WHITE = (255, 255, 255, 255)

STYLES: dict[str, dict[str, Any]] = {
    "clean": {
        "about": "Bold white sentence-case text with a dark outline. Works on any footage.",
        "caption": {
            "font": ("Montserrat.ttf", 800),
            "size": 90,
            "upper": False,
            "fill": WHITE,
            "stroke": 10,
            "stroke_fill": INK,
            "shadow": True,
            "box": None,
            "max_words": 3,
            "max_chars": 18,
            "highlight": (255, 214, 10, 255),
        },
        "title": {
            "font": ("Montserrat.ttf", 900),
            "size": 92,
            "upper": False,
            "fill": WHITE,
            "stroke": 10,
            "stroke_fill": INK,
            "shadow": True,
            "box": None,
        },
    },
    "punch": {
        "about": "Heavy upper-case words, two or three at a time, spoken word in yellow.",
        "caption": {
            "font": ("ArchivoBlack-Regular.ttf", None),
            "size": 96,
            "upper": True,
            "fill": WHITE,
            "stroke": 12,
            "stroke_fill": (0, 0, 0, 255),
            "shadow": True,
            "box": None,
            "max_words": 3,
            "max_chars": 16,
            "highlight": (255, 230, 0, 255),
            "highlight_default": True,
        },
        "title": {
            "font": ("Anton-Regular.ttf", None),
            "size": 148,
            "upper": True,
            "fill": WHITE,
            "stroke": 9,
            "stroke_fill": (0, 0, 0, 255),
            "shadow": True,
            "box": None,
            "leading": 1.16,
        },
    },
    "boxed": {
        "about": "Dark text on a white rounded box. Stays readable over busy backgrounds.",
        "caption": {
            "font": ("Montserrat.ttf", 700),
            "size": 62,
            "upper": False,
            "fill": INK,
            "stroke": 0,
            "stroke_fill": INK,
            "shadow": False,
            "box": {"fill": (255, 255, 255, 245), "radius": 26, "pad_x": 34, "pad_y": 20},
            "max_words": 4,
            "max_chars": 26,
            "highlight": (10, 102, 255, 255),
        },
        "title": {
            "font": ("Montserrat.ttf", 800),
            "size": 76,
            "upper": False,
            "fill": WHITE,
            "stroke": 0,
            "stroke_fill": INK,
            "shadow": False,
            "box": {"fill": (12, 12, 16, 240), "radius": 30, "pad_x": 40, "pad_y": 26},
        },
    },
}

_SYSTEM_FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/arialbd.ttf",
)


@functools.lru_cache(maxsize=64)
def _load(path: str, size: int, weight: int | None):
    from PIL import ImageFont

    font = ImageFont.truetype(path, size=size)
    if weight is not None:
        try:
            font.set_variation_by_axes([weight])
        except (OSError, AttributeError):
            pass  # static build of the font, or a FreeType without variable-font support
    return font


@functools.lru_cache(maxsize=64)
def _system_font_for(sample: str) -> str | None:
    """A font on this machine that can draw the character `sample`, or None."""
    candidates: list[str] = []
    fc_match = shutil.which("fc-match")
    if fc_match:
        proc = subprocess.run(
            [fc_match, "-f", "%{file}", f"sans-serif:bold:charset={ord(sample):x}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and Path(proc.stdout.strip()).is_file():
            candidates.append(proc.stdout.strip())
    candidates += [p for p in _SYSTEM_FONTS if Path(p).is_file()]
    for path in candidates:
        try:
            if _covers(_load(path, 40, None), sample):
                return path
        except OSError:
            continue
    return None


def _exotic(text: str) -> list[str]:
    """Characters outside the Latin range that the bundled fonts may not have."""
    return sorted(
        {
            ch
            for ch in text
            if ord(ch) > 0x024F and not ch.isspace() and ord(ch) not in (0x2019, 0x2026)
        }
    )


def _covers(font: Any, text: str) -> bool:
    """True when the font has a glyph for every non-Latin character in `text`."""
    exotic = _exotic(text)
    if not exotic:
        return True
    missing = font.getmask("\U0010ffff").getbbox()
    blank = bytes(font.getmask("\U0010ffff"))
    return all(
        not (font.getmask(ch).getbbox() == missing and bytes(font.getmask(ch)) == blank)
        for ch in exotic
    )


def pick_font(spec: dict[str, Any], size: int, text: str, custom: str | None = None):
    """Return (font, label). Falls back to a system font for scripts the bundle lacks."""
    if custom:
        return _load(str(Path(custom).expanduser()), size, None), str(custom)
    name, weight = spec["font"]
    font = _load(str(FONT_DIR / name), size, weight)
    if _covers(font, text):
        return font, name
    for ch in _exotic(text):
        if not _covers(font, ch):
            system = _system_font_for(ch)
            if system:
                return _load(system, size, None), f"system font ({Path(system).name})"
            break
    return font, name


def can_draw(text: str, spec: dict[str, Any], custom: str | None = None) -> bool:
    """False when no font to hand has every character of `text` (it would show as boxes)."""
    return _covers(pick_font(spec, 40, text, custom)[0], text)


def _balanced_lines(font: Any, words: list[str], max_w: int, max_lines: int) -> list[str] | None:
    """Fewest lines that fit `max_w`, broken so the lines are as even as possible."""

    def width(items: list[str]) -> float:
        return font.getlength(" ".join(items))

    if width(words) <= max_w:
        return [" ".join(words)]
    count = len(words)
    for lines in range(2, max_lines + 1):
        if count < lines:
            break
        best: tuple[float, list[str]] | None = None

        def walk(start: int, left: int, acc: list[list[str]]) -> None:
            nonlocal best
            if left == 1:
                rows = acc + [words[start:]]
                widths = [width(r) for r in rows]
                if max(widths) <= max_w:
                    score = max(widths) - min(widths)
                    if best is None or score < best[0]:
                        best = (score, [" ".join(r) for r in rows])
                return
            for cut in range(start + 1, count - left + 2):
                walk(cut, left - 1, acc + [words[start:cut]])

        walk(0, lines, [])
        if best is not None:
            return best[1]
    return None


def _line_metrics(font: Any, spec: dict[str, Any]) -> tuple[int, int, int]:
    """(height above the baseline, depth below it, distance between baselines).

    Measured from the letters the style actually shows rather than the font's own line
    box, which for display fonts is far taller than the visible text.
    """
    upper = bool(spec.get("upper"))
    rise = -font.getbbox("HEX" if upper else "Hkd", anchor="ls")[1]
    drop = 0 if upper else font.getbbox("gyp", anchor="ls")[3]
    advance = int(round((rise + drop) * float(spec.get("leading", 1.22 if upper else 1.12))))
    return int(rise), int(drop), advance


def block_height(font: Any, spec: dict[str, Any], lines: int) -> int:
    rise, drop, advance = _line_metrics(font, spec)
    return (lines - 1) * advance + rise + drop


def fit_text(
    spec: dict[str, Any],
    text: str,
    max_w: int,
    max_lines: int,
    custom: str | None = None,
    max_h: int | None = None,
    floor: float = 0.6,
):
    """Choose a size and line breaks so the text fits.

    Returns (font, label, lines, size, fits). Tries the style's own size first and steps
    down. If nothing fits by `floor` of that size, the smallest attempt comes back with
    fits=False so the caller can try somewhere else or report it.
    """
    words = text.split()
    base = int(spec["size"])
    smallest = max(18, int(base * floor))
    size = base
    while True:
        font, label = pick_font(spec, size, text, custom)
        lines = _balanced_lines(font, words, max_w, max_lines) if words else [""]
        fits_h = lines is not None and (
            max_h is None or block_height(font, spec, len(lines)) <= max_h
        )
        if lines is not None and fits_h:
            return font, label, lines, size, True
        if size <= smallest:
            if lines is None and words:  # a word wider than the frame: shrink until it is inside
                widest = max(font.getlength(w) for w in words)
                size = max(18, int(size * max_w / widest) - 1)
                font, label = pick_font(spec, size, text, custom)
                lines = _balanced_lines(font, words, max_w, max(max_lines, len(words)))
            return font, label, lines or [" ".join(words)], size, False
        size = max(smallest, size - max(2, base // 18))


def render_block(
    canvas: tuple[int, int],
    lines: list[str],
    font: Any,
    spec: dict[str, Any],
    *,
    centre_x: int,
    top: int | None = None,
    centre_y: int | None = None,
    active: tuple[int, int] | None = None,
    highlight: tuple[int, int, int, int] | None = None,
):
    """Draw centred lines of text. Returns (RGBA image, bbox of the visible block)."""
    from PIL import Image, ImageDraw, ImageFilter

    stroke = int(spec.get("stroke", 0))
    rise, _drop, advance = _line_metrics(font, spec)
    block_h = block_height(font, spec, len(lines))
    widths = [font.getlength(line) for line in lines]
    block_w = int(max(widths)) if widths else 0
    if top is None:
        top = int((centre_y if centre_y is not None else canvas[1] // 2) - block_h / 2)

    image = Image.new("RGBA", canvas, (0, 0, 0, 0))
    box = spec.get("box")
    pad_x = int(box["pad_x"]) if box else stroke + 6
    pad_y = int(box["pad_y"]) if box else stroke + 6
    if box and not spec.get("upper"):
        pad_y += 4  # optical balance: descenders are rarer than capitals
    bbox = (
        int(centre_x - block_w / 2 - pad_x),
        int(top - pad_y),
        int(centre_x + block_w / 2 + pad_x),
        int(top + block_h + pad_y),
    )
    if box:
        ImageDraw.Draw(image).rounded_rectangle(bbox, radius=int(box["radius"]), fill=box["fill"])

    text_layer = Image.new("RGBA", canvas, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)
    for i, line in enumerate(lines):
        baseline = top + rise + i * advance
        left = centre_x - widths[i] / 2
        draw.text(
            (left, baseline),
            line,
            font=font,
            fill=spec["fill"],
            anchor="ls",
            stroke_width=stroke,
            stroke_fill=spec["stroke_fill"],
        )
        if active is not None and highlight is not None and active[0] == i:
            parts = line.split(" ")
            if 0 <= active[1] < len(parts):
                prefix = " ".join(parts[: active[1]])
                offset = font.getlength(prefix + " ") if prefix else 0.0
                draw.text(
                    (left + offset, baseline),
                    parts[active[1]],
                    font=font,
                    fill=highlight,
                    anchor="ls",
                )

    if spec.get("shadow"):
        alpha = text_layer.getchannel("A")
        shadow = Image.new("RGBA", canvas, (0, 0, 0, 0))
        shadow.paste((0, 0, 0, 150), (0, 7), alpha)
        image = Image.alpha_composite(image, shadow.filter(ImageFilter.GaussianBlur(9)))
    return Image.alpha_composite(image, text_layer), bbox


def display_text(text: str, spec: dict[str, Any]) -> str:
    """Caption text as shown: trailing commas and full stops dropped, case applied."""
    cleaned = text.strip().rstrip(",;:").rstrip()
    if cleaned.endswith(".") and not cleaned.endswith(".."):
        cleaned = cleaned[:-1]
    return cleaned.upper() if spec.get("upper") else cleaned


def title_layout(text: str, style: str, framing: dict[str, Any], custom_font: str | None = None):
    """Decide where the title goes and how big it is.

    First choice is above the speaker's head, under the app header. When the head sits too
    high for that, the title goes under the chin and the captions move down to make room.
    """
    spec = STYLES[style]["title"]
    shown = text.strip().upper() if spec.get("upper") else text.strip()
    box = spec.get("box")
    max_w = MAX_TEXT_W - (2 * int(box["pad_x"]) if box else 0)
    pad_y = int(box["pad_y"]) if box else int(spec.get("stroke", 0)) + 6

    def attempt(top: int, lowest: int, floor: float):
        _font, label, lines, size, fits = fit_text(
            spec, shown, max_w, 3, custom_font, max_h=lowest - top - 2 * pad_y, floor=floor
        )
        font = pick_font(spec, size, shown, custom_font)[0]
        height = block_height(font, spec, len(lines)) + 2 * pad_y
        return {
            "text": shown,
            "lines": lines,
            "size": size,
            "font": label,
            "top": top,
            "bottom": top + height,
            "fits": fits,
        }

    top, lowest = layout.title_room(framing)
    result = None
    if lowest - top >= 96:
        result = attempt(top, lowest, 0.62)
        result["place"] = "top"
    face = framing.get("face", {})
    if (result is None or not result["fits"]) and face.get("found") and framing["mode"] != "fit":
        under_top = int(face["bottom"] * TARGET_H) + 44
        under = attempt(under_top, min(under_top + 340, layout.SAFE_BOTTOM - 230), 0.62)
        if under["fits"]:
            under["place"] = "under"
            result = under
    if result is None:  # nowhere clear of the face: keep it at the top and say so
        result = attempt(top, top + 340, 0.62)
        result.update({"place": "top", "fits": False})
    return result


def title_image(placed: dict[str, Any], style: str, custom_font: str | None = None):
    """Full-frame title layer for a layout made by `title_layout`. Returns (image, bbox)."""
    spec = STYLES[style]["title"]
    box = spec.get("box")
    pad_y = int(box["pad_y"]) if box else int(spec.get("stroke", 0)) + 6
    font = pick_font(spec, int(placed["size"]), placed["text"], custom_font)[0]
    return render_block(
        (TARGET_W, TARGET_H),
        placed["lines"],
        font,
        spec,
        centre_x=TARGET_W // 2,
        top=int(placed["top"]) + pad_y,
    )


def caption_frames(
    cue: dict[str, Any], style: str, *, highlight: bool, custom_font: str | None = None
):
    """Caption layers for one cue.

    Returns (frames, info) where frames is a list of (start, end, image, active_word).
    With highlighting there is one frame per spoken word; otherwise one for the cue.
    """
    spec = STYLES[style]["caption"]
    words = [shown for shown in (display_text(w["text"], spec) for w in cue["words"]) if shown]
    text = " ".join(words)
    box = spec.get("box")
    max_w = MAX_TEXT_W - (2 * int(box["pad_x"]) if box else 0)
    font, label, lines, size, _fits = fit_text(spec, text, max_w, 2, custom_font)

    positions: list[tuple[int, int]] = []
    for line_no, line in enumerate(lines):
        positions.extend((line_no, k) for k in range(len(line.split(" "))))

    def draw(active: tuple[int, int] | None):
        return render_block(
            (TARGET_W, STRIP_H),
            lines,
            font,
            spec,
            centre_x=TARGET_W // 2,
            centre_y=STRIP_H // 2,
            active=active,
            highlight=spec["highlight"] if active is not None else None,
        )

    frames = []
    timed = cue["words"]
    if highlight and len(positions) == len(timed) and timed:
        for k, word in enumerate(timed):
            start = cue["start"] if k == 0 else float(word["start"])
            end = cue["end"] if k == len(timed) - 1 else float(timed[k + 1]["start"])
            if end - start < 0.02:
                continue
            image, bbox = draw(positions[k])
            frames.append((round(start, 3), round(end, 3), image, k))
    if not frames:
        image, bbox = draw(None)
        frames.append((cue["start"], cue["end"], image, None))
    return frames, {"text": text, "lines": lines, "bbox": list(bbox), "font": label, "size": size}


def pop_frame(image: Any, scale: float):
    """A slightly smaller, slightly transparent copy of a caption layer, for the pop-in."""
    from PIL import Image

    width, height = image.size
    small = image.resize((max(2, int(width * scale)), max(2, int(height * scale))), Image.LANCZOS)
    out = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    out.paste(small, ((width - small.width) // 2, (height - small.height) // 2))
    alpha = out.getchannel("A").point(lambda v: int(v * (0.55 + 0.45 * scale)))
    out.putalpha(alpha)
    return out


def cover_image(path: str | Path, size: tuple[int, int]):
    """Scale and centre-crop an image to fill `size`."""
    from PIL import Image, ImageOps

    with Image.open(path) as img:
        return ImageOps.fit(ImageOps.exif_transpose(img).convert("RGB"), size, Image.LANCZOS)


def card_geometry(
    src_w: int, src_h: int, centre_y: int, lowest: int, max_w: int = 944, max_h: int = 860
):
    """Size and position of an overlay card that keeps the picture's own shape.

    The card is centred on `centre_y` (the speaker's face when known, so the face is fully
    covered instead of half hidden) and kept between the app header and `lowest`.
    """
    room = max(200, lowest - layout.SAFE_TOP)
    scale = min(max_w / src_w, min(max_h, room) / src_h)
    width, height = max(2, int(src_w * scale) // 2 * 2), max(2, int(src_h * scale) // 2 * 2)
    left = (TARGET_W - width) // 2
    top = int(
        min(max(layout.SAFE_TOP, centre_y - height // 2), max(layout.SAFE_TOP, lowest - height))
    )
    return {"w": width, "h": height, "x": left, "y": top}


def card_layers(geometry: dict[str, int], picture: Any | None = None, radius: int = 34):
    """Rounded card pieces. Returns (shadow layer, corner mask, flattened card or None).

    The shadow is a full-frame layer. The mask rounds the corners of a video card. When a
    still picture is given, the third item is the finished card as one full-frame layer.
    """
    from PIL import Image, ImageDraw, ImageFilter

    w, h, x, y = geometry["w"], geometry["h"], geometry["x"], geometry["y"]
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    shadow = Image.new("RGBA", (TARGET_W, TARGET_H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (x, y + 14, x + w, y + h + 14), radius=radius, fill=(0, 0, 0, 120)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    flat = None
    if picture is not None:
        flat = shadow.copy()
        flat.paste(picture.resize((w, h), Image.LANCZOS).convert("RGB"), (x, y), mask)
    return shadow, mask, flat
