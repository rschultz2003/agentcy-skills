"""Find pauses from the audio itself, with thresholds measured from the recording.

A fixed loudness threshold fails as soon as a room has background noise. Everything here
is relative to two levels measured from the clip: the noise floor and the speech level.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

HOP = 0.01  # seconds between envelope frames
WINDOW = 0.02  # seconds of audio per envelope frame
MIN_SNR_DB = 8.0  # below this the envelope cannot separate speech from background


@dataclass(frozen=True)
class Levels:
    noise_db: float
    speech_db: float
    gate_db: float  # below this a frame is not speech
    floor_db: float  # below this a frame is at the noise floor
    reliable: bool

    @property
    def snr_db(self) -> float:
        return self.speech_db - self.noise_db


def envelope_db(samples: Any, rate: int):
    """Short-time RMS level in dB, one value every HOP seconds, lightly smoothed."""
    import numpy as np

    hop_n = max(1, int(round(rate * HOP)))
    win_n = max(hop_n, int(round(rate * WINDOW)))
    if len(samples) < win_n:
        return np.full(1, -100.0, dtype=np.float32)
    squares = np.concatenate(([0.0], np.cumsum(samples.astype(np.float64) ** 2)))
    starts = np.arange(0, len(samples) - win_n + 1, hop_n)
    energy = (squares[starts + win_n] - squares[starts]) / win_n
    env = 10.0 * np.log10(np.maximum(energy, 1e-10))
    if len(env) >= 5:  # 5-frame median removes single-frame clicks
        padded = np.pad(env, 2, mode="edge")
        stacked = np.stack([padded[i : i + len(env)] for i in range(5)])
        env = np.median(stacked, axis=0)
    return env.astype(np.float32)


def measure_levels(env: Any) -> Levels:
    """Estimate the noise floor and speech level, then derive the two thresholds."""
    import numpy as np

    # The quietest few percent of the clip, so a recording with very little silence in it
    # (or a finished edit whose pauses are already short) still shows its noise floor.
    low = float(np.percentile(env, 3))
    speech = float(np.percentile(env, 95))
    quiet = env[env <= low + 3.0]
    noise = float(np.median(quiet)) if len(quiet) else low
    snr = speech - noise
    margin = min(14.0, max(6.0, 0.35 * snr))
    gate = max(noise + margin, speech - 30.0)
    floor = min(gate, max(noise + 4.0, speech - 40.0))
    return Levels(
        noise_db=round(noise, 2),
        speech_db=round(speech, 2),
        gate_db=round(gate, 2),
        floor_db=round(floor, 2),
        reliable=snr >= MIN_SNR_DB,
    )


def _runs(mask: Any) -> list[tuple[int, int]]:
    """Contiguous True runs as [start, end) index pairs."""
    import numpy as np

    if not len(mask):
        return []
    padded = np.concatenate(([False], mask, [False]))
    edges = np.flatnonzero(padded[1:] != padded[:-1])
    return [(int(edges[i]), int(edges[i + 1])) for i in range(0, len(edges), 2)]


def find_pauses(
    env: Any,
    levels: Levels,
    *,
    min_pause: float = 0.16,
    bridge: float = 0.04,
) -> list[tuple[float, float]]:
    """Quiet stretches as (start, end) seconds, trimmed inward to the noise floor.

    Trimming to the floor leaves the decay of the previous word and the soft start of the
    next word outside the pause, so a cut placed inside a pause cannot clip either one.
    """
    if not levels.reliable:
        return []
    below = env < levels.gate_db
    # Bridge very short blips above the gate (clicks, lip noise) inside a quiet stretch.
    bridge_n = int(round(bridge / HOP))
    for start, end in _runs(~below):
        if 0 < start and end < len(below) and (end - start) <= bridge_n:
            below[start:end] = True

    pauses: list[tuple[float, float]] = []
    total = len(env)
    for start, end in _runs(below):
        while start < end and env[start] > levels.floor_db:
            start += 1
        while end > start and env[end - 1] > levels.floor_db:
            end -= 1
        if end <= start:
            continue
        a = 0.0 if start == 0 else start * HOP + 0.005
        b = (end - 1) * HOP + WINDOW - 0.005
        if end == total:
            b = total * HOP + WINDOW
        if b - a >= min_pause:
            pauses.append((round(a, 3), round(b, 3)))
    return pauses


def merge_across_noises(
    pauses: list[tuple[float, float]],
    word_spans: list[tuple[float, float]],
    *,
    max_noise: float = 0.6,
) -> tuple[list[tuple[float, float]], int]:
    """Join two pauses separated by a short sound that carries no transcribed word.

    That sound is a breath, a click or an untranscribed filler. A sound that any word's
    time range touches is left alone: word times are approximate, and wrongly keeping a
    breath costs far less than cutting a word. Returns the merged pauses and how many
    such sounds were absorbed.
    """
    if not pauses:
        return [], 0
    merged = [pauses[0]]
    absorbed = 0
    for a, b in pauses[1:]:
        prev_a, prev_b = merged[-1]
        gap = a - prev_b
        has_word = any(min(end, a) - max(start, prev_b) > 0.02 for start, end in word_spans)
        if gap <= max_noise and not has_word:
            merged[-1] = (prev_a, b)
            absorbed += 1
        else:
            merged.append((a, b))
    return merged, absorbed


def pauses_from_words(
    words: list[dict[str, Any]],
    known: list[tuple[float, float]],
    *,
    min_gap: float = 0.7,
    guard: float = 0.2,
) -> list[tuple[float, float]]:
    """Fallback pauses from long gaps between transcribed words.

    Used where the audio could not show a pause (music or heavy noise under the voice).
    Word timestamps are less exact than audio, so each side keeps a generous guard.
    """
    extra: list[tuple[float, float]] = []
    for prev, nxt in zip(words, words[1:]):
        gap_a, gap_b = float(prev["end"]), float(nxt["start"])
        if gap_b - gap_a < min_gap:
            continue
        covered = sum(max(0.0, min(b, gap_b) - max(a, gap_a)) for a, b in known)
        if covered >= 0.5 * (gap_b - gap_a):
            continue
        a, b = gap_a + guard, gap_b - guard
        if b - a >= 0.2:
            extra.append((round(a, 3), round(b, 3)))
    return extra


def settle_words(
    words: list[dict[str, Any]],
    pauses: list[tuple[float, float]],
    duration: float,
    *,
    reach: float = 0.4,
) -> list[dict[str, Any]]:
    """Pull each word's times inside the stretch of sound it was really spoken in.

    Speech models often stretch the first word after a silence back into that silence, or
    the last word forward into the next one. The audio knows where the sound is, so a
    word is clipped to the stretch of sound it overlaps most, and a word placed wholly
    inside a silence is moved to the nearest edge of sound within `reach` seconds.
    """
    if not pauses:
        return [dict(w) for w in words]
    islands: list[tuple[float, float]] = []
    cursor = 0.0
    for a, b in sorted(pauses):
        if a - cursor > 0.02:
            islands.append((cursor, a))
        cursor = max(cursor, b)
    if duration - cursor > 0.02:
        islands.append((cursor, duration))
    if not islands:
        return [dict(w) for w in words]

    settled: list[dict[str, Any]] = []
    for word in words:
        start, end = float(word["start"]), float(word["end"])
        home = max(islands, key=lambda i: min(end, i[1]) - max(start, i[0]))
        if min(end, home[1]) - max(start, home[0]) > 0:
            start, end = max(start, home[0]), min(end, home[1])
        else:
            length = min(max(end - start, 0.06), 0.25)
            before = min(islands, key=lambda i: abs(i[0] - end))
            after = min(islands, key=lambda i: abs(start - i[1]))
            if abs(before[0] - end) <= abs(start - after[1]) and abs(before[0] - end) <= reach:
                start, end = before[0], min(before[1], before[0] + length)
            elif abs(start - after[1]) <= reach:
                start, end = max(after[0], after[1] - length), after[1]
        settled.append({**word, "start": round(start, 3), "end": round(max(end, start + 0.02), 3)})
    for prev, cur in zip(settled, settled[1:]):
        # The model sometimes squeezes a word into a few hundredths of a second at the end
        # of the stretch it really took. If unclaimed sound sits just before it, with no
        # pause in between, that sound is the word: give it back.
        squeezed = cur["end"] - cur["start"] < 0.1
        gap = cur["start"] - prev["end"]
        if squeezed and gap > 0.15:
            silent = any(min(b, cur["start"]) - max(a, prev["end"]) > 0.05 for a, b in pauses)
            if not silent:
                want = min(gap, 0.07 * len(str(cur["text"]).strip()) + 0.12)
                cur["start"] = round(cur["start"] - want, 3)
    for prev, cur in zip(settled, settled[1:]):
        if cur["start"] < prev["start"]:
            cur["start"] = prev["start"]
            cur["end"] = max(cur["end"], cur["start"] + 0.02)
        if prev["end"] > cur["start"]:
            prev["end"] = max(prev["start"] + 0.01, cur["start"])
    return settled


def quietest_point(env: Any, around: float, radius: float = 0.08) -> float:
    """Time of the lowest level near `around`, for cutting between two joined words."""
    import numpy as np

    lo = max(0, int((around - radius) / HOP))
    hi = min(len(env), int((around + radius) / HOP) + 1)
    if hi <= lo:
        return around
    idx = lo + int(np.argmin(env[lo:hi]))
    return round(idx * HOP + WINDOW / 2.0, 3)


def longest_pause(pauses: list[tuple[float, float]], duration: float) -> float:
    """Longest pause that is not the lead-in or the tail."""
    inner = [b - a for a, b in pauses if a > 0.05 and b < duration - 0.05]
    return round(max(inner), 3) if inner else 0.0
