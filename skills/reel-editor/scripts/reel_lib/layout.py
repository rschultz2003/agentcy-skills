"""Where things go in the 1080x1920 frame: framing of the source, title and captions.

Safe zones keep text clear of the interface that short-video apps draw over the picture.
The numbers are a conservative blend of published guidance for the main platforms.
"""

from __future__ import annotations

from typing import Any

from . import TARGET_H, TARGET_W

SAFE_TOP = 270  # app header and status bar
SAFE_BOTTOM = TARGET_H - 340  # caption, audio and account row
SAFE_SIDE = 65
TITLE_TOP = SAFE_TOP + 16
CAPTION_CENTER_DEFAULT = 1250
CAPTION_CENTER_MIN = 1180
CAPTION_CENTER_MAX = 1390
CHIN_GAP = 250  # distance from the chin to the caption centre
TARGET_RATIO = TARGET_W / TARGET_H


def choose_framing(
    src_w: int, src_h: int, face: dict[str, Any], mode: str = "auto"
) -> dict[str, Any]:
    """Decide how a source frame becomes 9:16.

    Returns a dict with `mode`:
      full: same shape, scale only
      crop: cover the frame and crop around the speaker
      fit:  show the whole picture over a blurred copy of itself
    plus the numbers the renderer and the layout need.
    """
    if mode not in ("auto", "crop", "fit"):
        raise ValueError(f"Unknown framing mode: {mode}")
    ratio = src_w / src_h
    found = bool(face.get("found"))
    reason = ""

    if abs(ratio - TARGET_RATIO) < 0.012:
        return {"mode": "full", "reason": reason, "face": _face_out(face, 0.0, 1.0, 0.0, 1.0)}

    if ratio > TARGET_RATIO:  # wider than 9:16
        visible = TARGET_RATIO / ratio  # share of the source width that survives a crop
        want_fit = mode == "fit"
        if mode == "auto":
            if not found and visible < 0.85:
                want_fit = True
                reason = "no face found, so the whole picture is kept"
            elif found and face.get("people", 1) >= 2 and visible < 0.6:
                want_fit = True
                reason = "more than one person in shot, so the whole picture is kept"
            elif found and (face["cx_high"] - face["cx_low"]) > visible * 0.7:
                want_fit = True
                reason = "the speaker moves across the frame, so the whole picture is kept"
        if want_fit:
            band_h = TARGET_W / ratio
            band_top = (TARGET_H - band_h) / 2.0
            return {
                "mode": "fit",
                "band_top": round(band_top),
                "band_height": round(band_h),
                "reason": reason,
                "face": _face_out(face, 0.0, 1.0, -band_top / band_h, TARGET_H / band_h),
            }
        centre = face["cx"] if found else 0.5
        left = min(1.0 - visible, max(0.0, centre - visible / 2.0))
        if not found:
            reason = "no face found, so the crop is centred"
        return {
            "mode": "crop",
            "axis": "x",
            "offset": round(left / (1.0 - visible), 4) if visible < 1.0 else 0.5,
            "reason": reason,
            "face": _face_out(face, left, visible, 0.0, 1.0),
        }

    visible = ratio / TARGET_RATIO  # taller than 9:16: share of the source height kept
    if found:
        face_mid = (face["top"] + face["bottom"]) / 2.0
        top = min(1.0 - visible, max(0.0, face_mid - visible * 0.4))
    else:
        top = (1.0 - visible) / 2.0
    return {
        "mode": "crop",
        "axis": "y",
        "offset": round(top / (1.0 - visible), 4) if visible < 1.0 else 0.5,
        "reason": reason,
        "face": _face_out(face, 0.0, 1.0, top, visible),
    }


def _face_out(
    face: dict[str, Any], left: float, width: float, top: float, height: float
) -> dict[str, Any]:
    """Map the face box from source coordinates into the finished frame (0..1)."""
    if not face.get("found"):
        return {"found": False}
    cx = (face["cx"] - left) / width
    return {
        "found": True,
        "cx": round(cx, 4),
        "top": round((face["top"] - top) / height, 4),
        "bottom": round((face["bottom"] - top) / height, 4),
        "width": round(face["width"] / width, 4),
        "in_frame": 0.02 <= cx <= 0.98,
    }


def caption_centre(framing: dict[str, Any], title_bottom: int | None = None) -> int:
    """Vertical centre for captions: under the chin, inside the safe area.

    `title_bottom` is given when the title sits under the chin, so captions clear it.
    """
    if framing["mode"] == "fit":
        below = framing["band_top"] + framing["band_height"] + 120
        if below + 90 <= SAFE_BOTTOM:
            return int(below)
    face = framing.get("face", {})
    centre = CAPTION_CENTER_DEFAULT
    if face.get("found"):
        chin = face["bottom"] * TARGET_H
        centre = int(min(CAPTION_CENTER_MAX, max(CAPTION_CENTER_MIN, chin + CHIN_GAP)))
    if title_bottom is not None:
        centre = min(SAFE_BOTTOM - 100, max(centre, title_bottom + 170))
    return centre


def head_top(framing: dict[str, Any]) -> int | None:
    """Estimated top of the speaker's hair, in pixels, or None when no face is known."""
    face = framing.get("face", {})
    if not face.get("found") or framing["mode"] == "fit":
        return None
    return int((face["top"] - 0.3 * (face["bottom"] - face["top"])) * TARGET_H)


def title_room(framing: dict[str, Any]) -> tuple[int, int]:
    """(top, lowest bottom) for the title block: under the app header, above the head.

    When the head reaches up into that space the room comes back small or negative, and
    the title is placed under the chin instead.
    """
    if framing["mode"] == "fit":
        return TITLE_TOP, max(TITLE_TOP + 150, int(framing["band_top"]) - 24)
    hair = head_top(framing)
    if hair is None:
        return TITLE_TOP, TITLE_TOP + 340
    return TITLE_TOP, min(TITLE_TOP + 340, hair - 10)


def title_hits_face(framing: dict[str, Any], title_bottom: int) -> bool:
    """True when the title reaches down onto the face itself (not just the hair)."""
    face = framing.get("face", {})
    if not face.get("found") or framing["mode"] == "fit":
        return False
    return title_bottom > face["top"] * TARGET_H + 0.12 * (face["bottom"] - face["top"]) * TARGET_H
