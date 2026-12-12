"""Find the speaker's face so framing, titles and captions can be placed around it.

Uses the YuNet face detector (MIT licence, bundled in assets/models) through onnxruntime,
which is already installed as a dependency of the speech model. No extra packages.
"""

from __future__ import annotations

import functools
import statistics
from pathlib import Path
from typing import Any

from . import media

MODEL_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "assets"
    / "models"
    / "face_detection_yunet_2023mar.onnx"
)
INPUT_SIDE = 640
STRIDES = (8, 16, 32)


@functools.lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.log_severity_level = 3
    return ort.InferenceSession(
        str(MODEL_PATH), sess_options=options, providers=["CPUExecutionProvider"]
    )


def available() -> bool:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return MODEL_PATH.is_file()


def detect(image: Any, score_min: float = 0.6, nms_iou: float = 0.3) -> list[dict[str, float]]:
    """Detect faces in an RGB PIL image. Boxes are in pixels of that image."""
    import numpy as np
    from PIL import Image

    width, height = image.size
    scale = min(INPUT_SIDE / width, INPUT_SIDE / height)
    new_w, new_h = max(1, round(width * scale)), max(1, round(height * scale))
    canvas = Image.new("RGB", (INPUT_SIDE, INPUT_SIDE), (0, 0, 0))
    canvas.paste(image.resize((new_w, new_h), Image.BILINEAR), (0, 0))
    bgr = np.asarray(canvas, dtype=np.float32)[:, :, ::-1]
    tensor = np.ascontiguousarray(bgr.transpose(2, 0, 1)[None])

    session = _session()
    names = [o.name for o in session.get_outputs()]
    out = dict(zip(names, session.run(None, {session.get_inputs()[0].name: tensor})))

    boxes, scores = [], []
    for stride in STRIDES:
        cols = INPUT_SIDE // stride
        cls = out[f"cls_{stride}"][0, :, 0]
        obj = out[f"obj_{stride}"][0, :, 0]
        box = out[f"bbox_{stride}"][0]
        score = np.sqrt(np.clip(cls, 0.0, 1.0) * np.clip(obj, 0.0, 1.0))
        keep = np.flatnonzero(score >= score_min)
        if not keep.size:
            continue
        row, col = keep // cols, keep % cols
        cx = (col + box[keep, 0]) * stride
        cy = (row + box[keep, 1]) * stride
        w = np.exp(box[keep, 2]) * stride
        h = np.exp(box[keep, 3]) * stride
        boxes.append(np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1))
        scores.append(score[keep])
    if not boxes:
        return []
    all_boxes = np.concatenate(boxes) / scale
    all_scores = np.concatenate(scores)

    order = np.argsort(-all_scores)
    chosen: list[int] = []
    while order.size:
        i = int(order[0])
        chosen.append(i)
        rest = order[1:]
        if not rest.size:
            break
        x1 = np.maximum(all_boxes[i, 0], all_boxes[rest, 0])
        y1 = np.maximum(all_boxes[i, 1], all_boxes[rest, 1])
        x2 = np.minimum(all_boxes[i, 2], all_boxes[rest, 2])
        y2 = np.minimum(all_boxes[i, 3], all_boxes[rest, 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        area_i = (all_boxes[i, 2] - all_boxes[i, 0]) * (all_boxes[i, 3] - all_boxes[i, 1])
        area_r = (all_boxes[rest, 2] - all_boxes[rest, 0]) * (
            all_boxes[rest, 3] - all_boxes[rest, 1]
        )
        order = rest[inter / (area_i + area_r - inter + 1e-9) <= nms_iou]

    found = []
    for i in chosen:
        x1, y1, x2, y2 = (float(v) for v in all_boxes[i])
        x1, y1 = max(0.0, x1), max(0.0, y1)
        x2, y2 = min(float(width), x2), min(float(height), y2)
        if x2 - x1 >= 8 and y2 - y1 >= 8:
            found.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "score": float(all_scores[i])})
    return found


def summarise(per_frame: list[list[dict[str, float]]]) -> dict[str, Any]:
    """Reduce per-frame detections (normalised 0..1 boxes) to one steady description.

    The speaker is taken to be the largest face in each frame. `people` is the typical
    number of faces seen, so a two-person shot can be handled differently.
    """
    sampled = len(per_frame)
    main = [max(f, key=lambda b: (b["x2"] - b["x1"]) * (b["y2"] - b["y1"])) for f in per_frame if f]
    if sampled == 0 or len(main) < max(2, round(0.35 * sampled)):
        return {"found": False, "sampled": sampled, "seen": len(main)}
    cxs = sorted((b["x1"] + b["x2"]) / 2 for b in main)
    lo = cxs[int(0.1 * (len(cxs) - 1))]
    hi = cxs[int(round(0.9 * (len(cxs) - 1)))]
    counts = [len(f) for f in per_frame if f]
    return {
        "found": True,
        "sampled": sampled,
        "seen": len(main),
        "cx": round(statistics.median(cxs), 4),
        "top": round(statistics.median(b["y1"] for b in main), 4),
        "bottom": round(statistics.median(b["y2"] for b in main), 4),
        "width": round(statistics.median(b["x2"] - b["x1"] for b in main), 4),
        "cx_low": round(lo, 4),
        "cx_high": round(hi, 4),
        "people": int(statistics.median(counts)),
    }


def analyse(video_path: str | Path, duration: float, samples: int = 14) -> dict[str, Any]:
    """Sample frames across the video and describe where the speaker's face sits."""
    if not available():
        return {"found": False, "sampled": 0, "seen": 0, "reason": "detector unavailable"}
    count = max(4, min(samples, int(duration // 0.5) or 4))
    times = [duration * (i + 0.5) / count for i in range(count)]
    per_frame: list[list[dict[str, float]]] = []
    for t in times:
        try:
            frame = media.grab_frame(video_path, t, max_side=INPUT_SIDE)
        except media.MediaError:
            continue
        width, height = frame.size
        per_frame.append(
            [
                {
                    "x1": b["x1"] / width,
                    "y1": b["y1"] / height,
                    "x2": b["x2"] / width,
                    "y2": b["y2"] / height,
                }
                for b in detect(frame)
            ]
        )
    return summarise(per_frame)
