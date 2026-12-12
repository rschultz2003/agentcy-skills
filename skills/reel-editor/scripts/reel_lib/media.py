"""ffmpeg and ffprobe helpers: probing, audio extraction, frame grabs, loudness."""

from __future__ import annotations

import functools
import json
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

DEFAULT_FPS = 30.0
HDR_TRANSFERS = frozenset({"smpte2084", "arib-std-b67"})


class MediaError(RuntimeError):
    """A media tool failed in a way the user can act on."""


def require_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise MediaError(
            f"{name} was not found on PATH. Install ffmpeg "
            "(macOS: brew install ffmpeg | Debian/Ubuntu: sudo apt-get install -y ffmpeg)."
        )
    return found


def run(
    cmd: list[str], *, what: str, binary: bool = False, cwd: str | Path | None = None
) -> subprocess.CompletedProcess:
    """Run a command and raise MediaError with the tail of stderr on failure."""
    require_tool(cmd[0])
    proc = subprocess.run(cmd, capture_output=True, text=not binary, check=False, cwd=cwd)
    if proc.returncode != 0:
        err = (
            proc.stderr if isinstance(proc.stderr, str) else proc.stderr.decode("utf-8", "replace")
        )
        tail = "\n".join(err.strip().splitlines()[-8:])
        raise MediaError(f"{what} failed (exit {proc.returncode}).\n{tail}")
    return proc


def _parse_rate(rate: str | None) -> float:
    if not rate or rate in ("0/0", "N/A"):
        return DEFAULT_FPS
    try:
        if "/" in rate:
            num, den = rate.split("/", 1)
            value = float(num) / float(den) if float(den) else 0.0
        else:
            value = float(rate)
    except ValueError:
        return DEFAULT_FPS
    return value if 1.0 <= value <= 240.0 else DEFAULT_FPS


def probe(video_path: str | Path) -> dict[str, Any]:
    """Describe a video: display size (rotation applied), fps, duration, audio, HDR."""
    path = Path(video_path).expanduser().resolve()
    if not path.is_file():
        raise MediaError(f"File not found: {path}")
    proc = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-print_format",
            "json",
            str(path),
        ],
        what="ffprobe",
    )
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise MediaError(f"No video stream in {path.name}.")

    coded_w, coded_h = int(video.get("width", 0)), int(video.get("height", 0))
    sar = _parse_ratio(video.get("sample_aspect_ratio"))
    if abs(sar - 1.0) > 0.01:  # non-square pixels: the picture is shown wider or narrower
        coded_w = int(round(coded_w * sar / 2.0)) * 2
    rotation = 0
    for side in video.get("side_data_list", []) or []:
        if "rotation" in side:
            rotation = int(round(float(side["rotation"])))
            break
    if rotation == 0 and video.get("tags", {}).get("rotate") is not None:
        rotation = int(round(float(video["tags"]["rotate"])))
    rotation %= 360
    width, height = (coded_h, coded_w) if rotation in (90, 270) else (coded_w, coded_h)
    if width <= 0 or height <= 0:
        raise MediaError(f"Could not read the frame size of {path.name}.")

    whole = _seconds(data.get("format", {}).get("duration"))
    start = _seconds(data.get("format", {}).get("start_time")) or 0.0
    picture = _stream_end(video, start) or whole
    sound = (_stream_end(audio, start) or whole) if audio else None
    if not picture or picture <= 0:
        raise MediaError(f"Could not read the duration of {path.name}.")
    rate = video.get("avg_frame_rate")
    fps = _parse_rate(rate if rate not in (None, "0/0", "N/A") else video.get("r_frame_rate"))
    transfer = str(video.get("color_transfer") or "").lower()
    return {
        "path": str(path),
        "duration": round(picture, 3),  # how long there is a picture to show
        "audio_duration": round(sound, 3) if sound else None,
        "width": width,
        "height": height,
        "rotation": rotation,
        "fps": round(fps, 3),
        "has_audio": audio is not None,
        "video_codec": video.get("codec_name"),
        "pix_fmt": video.get("pix_fmt"),
        "color_transfer": transfer or None,
        "hdr": transfer in HDR_TRANSFERS,
    }


STANDARD_RATES = (
    (24000, 1001),
    (24, 1),
    (25, 1),
    (30000, 1001),
    (30, 1),
    (50, 1),
    (60000, 1001),
    (60, 1),
)


def _standard(fps: float) -> tuple[int, int]:
    return min(STANDARD_RATES, key=lambda r: abs(r[0] / r[1] - fps))


def output_fps(source_fps: float) -> float:
    """Frame rate for the finished video: the standard rate nearest the source, 24 to 60.

    A phone clip reported as 29.994 comes out at 30, and 29.97 stays exactly 30000/1001.
    """
    num, den = _standard(source_fps) if source_fps >= 23.5 else (24, 1)
    return num / den


def fps_arg(fps: float) -> str:
    """The rate as ffmpeg should be told it: an exact fraction for the standard rates."""
    num, den = _standard(fps)
    return f"{num}/{den}" if den != 1 else str(num)


def _seconds(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _stream_end(stream: dict[str, Any] | None, file_start: float) -> float | None:
    """When a stream stops, in seconds from the start of the file."""
    if not stream:
        return None
    length = _seconds(stream.get("duration"))
    if length is None:
        return None
    return max(0.0, (_seconds(stream.get("start_time")) or file_start) - file_start + length)


def _parse_ratio(text: Any) -> float:
    try:
        num, den = str(text).split(":", 1)
        return float(num) / float(den) if float(num) > 0 and float(den) > 0 else 1.0
    except (ValueError, ZeroDivisionError):
        return 1.0


def snap(t: float, fps: float) -> float:
    """Snap a time to the nearest frame boundary."""
    return round(max(0.0, round(float(t) * fps) / fps), 6)


def extract_wav(video_path: str | Path, dest: str | Path, rate: int = 16000) -> Path:
    """Write the first audio stream as 16-bit mono PCM, with time zero at the start of the file.

    Audio that begins after the picture is padded with silence so that every time measured
    on this audio means the same moment in the video.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-map",
            "0:a:0",
            "-af",
            f"aresample={rate}:first_pts=0",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        what="audio extraction",
    )
    return dest


def read_wav(path: str | Path):
    """Return (float32 samples in -1..1, sample rate) from a 16-bit mono WAV."""
    import numpy as np

    with wave.open(str(path), "rb") as handle:
        if handle.getsampwidth() != 2:
            raise MediaError("Expected 16-bit PCM audio.")
        rate = handle.getframerate()
        channels = handle.getnchannels()
        raw = handle.readframes(handle.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, rate


def grab_frame(video_path: str | Path, t: float, max_side: int | None = None):
    """Return one frame as an RGB PIL image (display rotation applied)."""
    import io

    from PIL import Image

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{max(0.0, t):.3f}",
        "-i",
        str(video_path),
    ]
    chain = "scale=trunc(iw*sar/2)*2:ih,setsar=1"
    if max_side:
        chain += f",scale='if(gt(iw,ih),{max_side},-2)':'if(gt(iw,ih),-2,{max_side})'"
    cmd += ["-vf", chain, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"]
    proc = run(cmd, what="frame grab", binary=True)
    if not proc.stdout:
        raise MediaError(f"No frame could be read at {t:.2f}s.")
    return Image.open(io.BytesIO(proc.stdout)).convert("RGB")


@functools.lru_cache(maxsize=None)
def ffmpeg_major() -> int:
    """Major version of the ffmpeg on this machine. Development builds count as the newest."""
    try:
        text = run(["ffmpeg", "-hide_banner", "-version"], what="ffmpeg version").stdout
    except MediaError:
        return 0
    match = re.search(r"ffmpeg version n?(\d+)\.", text)
    return int(match.group(1)) if match else 99


@functools.lru_cache(maxsize=None)
def has_filter(name: str) -> bool:
    try:
        proc = run(["ffmpeg", "-hide_banner", "-filters"], what="ffmpeg filter list")
    except MediaError:
        return False
    return bool(re.search(rf"^\s*\S+\s+{re.escape(name)}\s", proc.stdout, flags=re.MULTILINE))


def measure_loudness(media_path: str | Path) -> dict[str, float] | None:
    """Integrated loudness (LUFS) and true peak (dBTP) of the first audio stream."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(media_path),
            "-vn",
            "-map",
            "0:a:0",
            "-af",
            "loudnorm=print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, flags=re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        lufs, peak = float(data["input_i"]), float(data["input_tp"])
    except (ValueError, KeyError):
        return None
    if lufs != lufs or lufs < -69.0:  # NaN or digital silence
        return None
    return {"lufs": round(lufs, 2), "true_peak": round(peak, 2)}


def write_json(path: str | Path, payload: Any) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def read_json(path: str | Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path} is not valid JSON ({exc.msg}, line {exc.lineno}), so it could not be read."
        ) from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not a text file, so it could not be read.") from exc
