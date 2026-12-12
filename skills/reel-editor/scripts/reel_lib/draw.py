"""Draw titles, caption frames and overlay cards as transparent PNG layers.

Three styles share one drawing routine. Fonts ship with the skill (SIL Open Font
Licence, see assets/fonts), so output looks the same on every machine.
"""

from __future__ import annotations

import functools
import shutil
import subprocess
import unicodedata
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
        "about": "White captions with a dark outline under a white title box. Works anywhere.",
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
            "font": ("Montserrat.ttf", 800),
            "size": 74,
            "upper": False,
            "fill": INK,
            "stroke": 0,
            "stroke_fill": INK,
            "shadow": False,
            "box": {"fill": (255, 255, 255, 250), "radius": 30, "pad_x": 40, "pad_y": 26},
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
            "leading": 1.32,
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


_GLYPHS: dict[tuple[str, int | None, str], bool] = {}


def _has_glyphs(path: str, weight: int | None, chars: Any) -> bool:
    """True when the font file has a real glyph for every character given."""
    font = None
    for ch in chars:
        key = (path, weight, ch)
        if key not in _GLYPHS:
            font = font or _load(path, 40, weight)
            empty = font.getmask("\U0010ffff")
            mask = font.getmask(ch)
            _GLYPHS[key] = not (mask.getbbox() == empty.getbbox() and bytes(mask) == bytes(empty))
        if not _GLYPHS[key]:
            return False
    return True


def _letters(text: str) -> set[str]:
    return {ch for ch in text if not ch.isspace()}


def _droppable(ch: str) -> bool:
    """Symbols, emoji, marks and control characters: text still reads without them."""
    return unicodedata.category(ch)[0] in "SCM"


@functools.lru_cache(maxsize=256)
def _system_font_for(needed: str) -> str | None:
    """A font on this machine that has every character in `needed`, or None."""
    candidates: list[str] = []
    fc_match = shutil.which("fc-match")
    for sample in needed[:4] if fc_match else "":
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
            if _has_glyphs(path, None, needed):
                return path
        except OSError:
            continue
    return None


@functools.lru_cache(maxsize=512)
def _font_choice(font_name: str, weight: int | None, text: str, custom: str | None):
    """Which font file draws `text`, and which characters have to be left out.

    Returns (path, weight, label, dropped, complete). The style's own font is kept
    whenever it has the letters. A character it lacks that is a symbol or an emoji is
    left out rather than swapping the whole line into another font. Only when letters
    themselves are missing (another script) is a system font used, and only one that has
    every letter of the text. `complete` is False when no font could be found for some
    letters, which will then show as empty boxes.
    """
    if custom:
        path, weight, label = str(Path(custom).expanduser()), None, str(custom)
    else:
        path, label = str(FONT_DIR / font_name), font_name
    missing = sorted(ch for ch in _letters(text) if not _has_glyphs(path, weight, ch))
    if not missing:
        return path, weight, label, (), True
    hard = [ch for ch in missing if not _droppable(ch)]
    if hard and not custom:
        needed = "".join(sorted(ch for ch in _letters(text) if not _droppable(ch)))
        system = _system_font_for(needed)
        if system:
            dropped = tuple(
                ch for ch in missing if _droppable(ch) and not _has_glyphs(system, None, ch)
            )
            return system, None, f"system font ({Path(system).name})", dropped, True
    return path, weight, label, tuple(ch for ch in missing if _droppable(ch)), not hard


def pick_font(spec: dict[str, Any], size: int, text: str, custom: str | None = None):
    """Return (font, label) for drawing `text` in a style."""
    name, weight = spec["font"]
    path, weight, label, _dropped, _complete = _font_choice(name, weight, text, custom)
    return _load(path, size, weight), label


def clean_text(text: str, spec: dict[str, Any], custom: str | None = None) -> str:
    """`text` without the characters no font to hand can draw (emoji, mostly)."""
    name, weight = spec["font"]
    dropped = _font_choice(name, weight, text, custom)[3]
    if not dropped:
        return text
    return " ".join("".join(ch for ch in text if ch not in dropped).split())


def left_out(text: str, spec: dict[str, Any], custom: str | None = None) -> list[str]:
    """Characters that `clean_text` removes from `text`."""
    name, weight = spec["font"]
    return list(_font_choice(name, weight, text, custom)[3])


def can_draw(text: str, spec: dict[str, Any], custom: str | None = None) -> bool:
    """False when some letters of `text` have no font and would show as empty boxes."""
    name, weight = spec["font"]
    return bool(_font_choice(name, weight, text, custom)[4])


def uses_own_font(text: str, spec: dict[str, Any], custom: str | None = None) -> bool:
    """True when `text` is drawn in the style's own font (or the one given with --font)."""
    name, weight = spec["font"]
    return not _font_choice(name, weight, text, custom)[2].startswith("system font")


def _balanced_lines(font: Any, words: list[str], max_w: int, max_lines: int) -> list[str] | None:
    """Fewest lines that fit `max_w`, broken so the lines are as even as possible.

    Returns None when the words cannot fit in `max_lines` lines.
    """
    count = len(words)
    if count == 0:
        return [""]
    widths = [font.getlength(w) for w in words]
    space = font.getlength(" ")
    if max(widths) > max_w:
        return None
    before = [0.0]
    for w in widths:
        before.append(before[-1] + w)

    def span(i: int, j: int) -> float:  # width of words[i:j] on one line
        return before[j] - before[i] + space * (j - i - 1)

    for lines in range(1, min(max_lines, count) + 1):
        # best[k][j]: the most even way to set the first j words on k lines
        best: list[dict[int, tuple[float, float, int]]] = [{0: (0.0, 0.0, 0)}]
        for k in range(1, lines + 1):
            row: dict[int, tuple[float, float, int]] = {}
            for j in range(k, count - (lines - k) + 1):
                for i, (widest, spread, _) in best[k - 1].items():
                    if i >= j:
                        continue
                    width = span(i, j)
                    if width > max_w:
                        continue
                    cand = (max(widest, width), spread + width * width, i)
                    if j not in row or cand[:2] < row[j][:2]:
                        row[j] = cand
            best.append(row)
        if count in best[lines]:
            cuts, j = [], count
            for k in range(lines, 0, -1):
                i = best[k][j][2]
                cuts.append((i, j))
                j = i
            rows = [" ".join(words[i:j]) for i, j in reversed(cuts)]
            if all(font.getlength(row) <= max_w + 1 for row in rows):
                return rows
    return None


def _greedy_lines(font: Any, words: list[str], max_w: int) -> list[str]:
    """Plain word wrap, as many lines as it takes."""
    rows: list[str] = []
    for word in words:
        if rows and font.getlength(f"{rows[-1]} {word}") <= max_w:
            rows[-1] = f"{rows[-1]} {word}"
        else:
            rows.append(word)
    return rows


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
    down, never up. If nothing fits by `floor` of that size the smallest attempt comes
    back with fits=False: a single word wider than the frame is shrunk until it is
    inside, and text that needs more than `max_lines` lines is wrapped and cut off there.
    """
    words = text.split()
    base = int(spec["size"])
    smallest = max(18, int(base * floor))
    size = base
    while True:
        font, label = pick_font(spec, size, text, custom)
        lines = _balanced_lines(font, words, max_w, max_lines)
        if lines is not None and (max_h is None or block_height(font, spec, len(lines)) <= max_h):
            return font, label, lines, size, True
        if size <= smallest:
            break
        size = max(smallest, size - max(2, base // 18))

    widest = max((font.getlength(w) for w in words), default=0.0)
    if widest > max_w:
        size = max(18, min(size, int(size * max_w / widest) - 1))
        font, label = pick_font(spec, size, text, custom)
        lines = _balanced_lines(font, words, max_w, max_lines)
    if lines is None:
        lines = _greedy_lines(font, words, max_w)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(".,;: ") + "..."
    return font, label, lines, size, False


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


def display_text(text: str, spec: dict[str, Any], custom: str | None = None) -> str:
    """Caption text as shown: trailing commas and full stops dropped, case applied."""
    cleaned = clean_text(text, spec, custom).strip().rstrip(",;:").rstrip()
    if cleaned.endswith(".") and not cleaned.endswith(".."):
        cleaned = cleaned[:-1]
    return cleaned.upper() if spec.get("upper") else cleaned


class TitleTooLong(ValueError):
    """The title cannot be drawn inside the frame at a readable size."""


def title_layout(text: str, style: str, framing: dict[str, Any], custom_font: str | None = None):
    """Decide where the title goes and how big it is.

    It goes above the speaker's head when it fits there at close to full size, otherwise
    under the chin with the captions moved down to make room. A smaller size is tried in
    both places before giving up on keeping clear of the face. Returns a dict with the
    lines, the size, `place` ("top" or "under") and `clear`: False means it was drawn at
    the top over whatever is there. Raises TitleTooLong when it cannot fit the frame.
    """
    spec = STYLES[style]["title"]
    shown = " ".join(clean_text(text, spec, custom_font).split())
    shown = shown.upper() if spec.get("upper") else shown
    box = spec.get("box")
    max_w = MAX_TEXT_W - (2 * int(box["pad_x"]) if box else 0)
    pad_y = _title_pad(spec)

    def attempt(top: int, lowest: int, floor: float, start: float = 1.0):
        sized = {**spec, "size": int(spec["size"] * start)}
        _font, label, lines, size, fits = fit_text(
            sized, shown, max_w, 3, custom_font, max_h=lowest - top - 2 * pad_y, floor=floor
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

    rooms: dict[str, tuple[int, int]] = {"top": layout.title_room(framing)}
    face = framing.get("face", {})
    if face.get("found") and framing["mode"] != "fit":
        under_top = int(face["bottom"] * TARGET_H) + 64
        rooms["under"] = (under_top, min(under_top + 340, layout.SAFE_BOTTOM - 230))
    for floor in (0.86, 0.62):
        for place in ("top", "under"):
            top, lowest = rooms.get(place, (0, 0))
            if lowest - top < 96:
                continue
            placed = attempt(top, lowest, floor)
            if placed["fits"]:
                placed.update({"place": place, "clear": True})
                return placed
    # Nowhere is clear of the face. Draw it at the top at its smallest size, so it covers as
    # little as it can, and let the check say so.
    placed = attempt(layout.TITLE_TOP, layout.TITLE_TOP + 430, 0.8, start=0.62)
    if not placed["fits"]:
        count = len(shown.split())
        raise TitleTooLong(
            "The title has a word too long to fit on screen. Use shorter words."
            if count == 1
            else f"The title is too long to fit on screen ({count} words). "
            "Use seven words or fewer."
        )
    placed.update({"place": "top", "clear": False})
    return placed


def _title_pad(spec: dict[str, Any]) -> int:
    box = spec.get("box")
    return int(box["pad_y"]) if box else int(spec.get("stroke", 0)) + 6


def title_image(placed: dict[str, Any], style: str, custom_font: str | None = None):
    """Full-frame title layer for a layout made by `title_layout`. Returns (image, bbox)."""
    spec = STYLES[style]["title"]
    pad_y = _title_pad(spec)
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
    words = [
        shown
        for shown in (display_text(w["text"], spec, custom_font) for w in cue["words"])
        if shown
    ]
    text = " ".join(words)
    box = spec.get("box")
    max_w = MAX_TEXT_W - (2 * int(box["pad_x"]) if box else 2 * int(spec.get("stroke", 0)) + 20)
    # One line, slightly smaller if need be, before two lines: captions that jump between
    # one line and two are harder to read than captions that change size a little.
    font, label, lines, size, fits = fit_text(spec, text, max_w, 1, custom_font, floor=0.84)
    if not fits:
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


def backdrop_image(path: str | Path, size: tuple[int, int]):
    """A picture shown whole: fitted to the frame's width over a blurred copy of itself."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps

    with Image.open(path) as img:
        picture = ImageOps.exif_transpose(img).convert("RGB")
    back = ImageOps.fit(picture, (size[0] // 4, size[1] // 4), Image.BILINEAR)
    back = back.filter(ImageFilter.GaussianBlur(14)).resize(size, Image.BILINEAR)
    back = ImageEnhance.Brightness(back).enhance(0.55)
    height = max(2, round(size[0] * picture.height / picture.width))
    front = picture.resize((size[0], height), Image.LANCZOS)
    back.paste(front, (0, backdrop_top(height, size[1])))
    return back


def backdrop_top(height: int, frame_h: int = TARGET_H) -> int:
    """Where a fitted picture sits: a little above centre, clear of the captions."""
    return max(0, round((frame_h - height) * 0.42))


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
