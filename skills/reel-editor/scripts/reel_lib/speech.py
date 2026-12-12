"""Local speech-to-text with word timestamps. No network access at edit time."""

from __future__ import annotations

import importlib.util
from typing import Any

DEFAULT_MODEL = "small"


class SpeechError(RuntimeError):
    """Transcription cannot run; the message says what to do."""


def backend_installed() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def load_model(model_name: str = DEFAULT_MODEL, *, allow_download: bool = False):
    if not backend_installed():
        raise SpeechError(
            "The speech model library is missing. Run `reel.py doctor` for the install command."
        )
    from faster_whisper import WhisperModel

    try:
        return WhisperModel(
            model_name, device="cpu", compute_type="int8", local_files_only=not allow_download
        )
    except Exception as exc:  # the library raises several unrelated types here
        if allow_download:
            raise SpeechError(f"Could not download the '{model_name}' speech model: {exc}") from exc
        flag = "" if model_name == DEFAULT_MODEL else f" --model {model_name}"
        raise SpeechError(
            f"The '{model_name}' speech model is not on this machine yet. "
            f"Run `reel.py doctor --fix{flag}` once while online to download it."
        ) from exc


def _prompt(vocab: str | None) -> str | None:
    """The speaker's names and terms, as a hint to the model.

    The hint ends in a full stop on purpose. Given a bare list of words, the model copies
    that style and stops writing full stops itself, which loses every sentence break.
    """
    words = (vocab or "").strip().rstrip(".").strip()
    return f"{words}." if words else None


def transcribe(
    samples: Any,
    *,
    model: Any = None,
    model_name: str = DEFAULT_MODEL,
    language: str | None = None,
    vocab: str | None = None,
) -> dict[str, Any]:
    """Transcribe 16 kHz mono float32 samples into words with start and end times.

    Audio is passed as an array, so nothing depends on the audio-decoding library that
    ships alongside the speech model.
    """
    import numpy as np

    if model is None:
        model = load_model(model_name)
    audio = np.ascontiguousarray(samples, dtype=np.float32)
    duration = len(audio) / 16000.0
    if len(audio) < 1600 or float(np.max(np.abs(audio))) < 1e-4:
        return {"language": language or "unknown", "words": []}

    segments, info = model.transcribe(
        audio,
        language=language,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
        initial_prompt=_prompt(vocab),
    )
    words: list[dict[str, Any]] = []
    for segment in segments:
        for item in segment.words or []:
            text = str(item.word).strip()
            if not text:
                continue
            start = max(0.0, min(duration, float(item.start)))
            end = max(start + 0.02, min(duration, float(item.end)))
            if words and start < words[-1]["end"]:
                start = min(words[-1]["end"], end - 0.02)
            words.append({"text": text, "start": round(start, 3), "end": round(end, 3)})
    return {"language": getattr(info, "language", None) or language or "unknown", "words": words}
