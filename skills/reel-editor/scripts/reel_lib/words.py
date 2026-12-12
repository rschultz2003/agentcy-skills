"""Transcript operations: sentences, phrase matching, fixes, and caption chunking."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

FILLERS = frozenset({"um", "uh", "ah", "erm", "er", "uhm", "umm", "uhh", "hmm", "mm"})
_TOKEN_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", flags=re.UNICODE)
_SENTENCE_END_RE = re.compile(r"[.!?…]+[\"'’”)\]]*$")
_CLOSING_RE = re.compile(r"[.,!?;:…]+[\"'’”)\]]*$")
_SOFT_BREAK_RE = re.compile(r"[,;:]+[\"'’”)\]]*$")


def tokens(text: str) -> list[str]:
    """Lower-case word tokens with punctuation removed."""
    return [t.replace("’", "'") for t in _TOKEN_RE.findall(text.lower())]


def ends_sentence(text: str) -> bool:
    return bool(_SENTENCE_END_RE.search(text.strip()))


def soft_break(text: str) -> bool:
    return bool(_SOFT_BREAK_RE.search(text.strip()))


def is_filler(text: str) -> bool:
    toks = tokens(text)
    return len(toks) == 1 and toks[0] in FILLERS


def sentences(words: list[dict[str, Any]], long_gap: float = 1.2) -> list[dict[str, Any]]:
    """Group words into sentences for reading and reviewing."""
    out: list[dict[str, Any]] = []
    first = 0
    for i, word in enumerate(words):
        last_word = i == len(words) - 1
        gap = 0.0 if last_word else float(words[i + 1]["start"]) - float(word["end"])
        if last_word or ends_sentence(str(word["text"])) or gap >= long_gap:
            chunk = words[first : i + 1]
            out.append(
                {
                    "n": len(out) + 1,
                    "first": first,
                    "last": i,
                    "start": float(chunk[0]["start"]),
                    "end": float(chunk[-1]["end"]),
                    "text": " ".join(str(w["text"]) for w in chunk),
                }
            )
            first = i + 1
    return out


def find_span(
    words: list[dict[str, Any]],
    phrase: str,
    *,
    min_ratio: float = 0.78,
    after: int = 0,
) -> tuple[int, int] | None:
    """Locate `phrase` in the transcript. Returns inclusive word indices, or None.

    Exact token match first, then a fuzzy match that tolerates one or two misheard or
    missing words. Searching starts at word index `after`.
    """
    target = tokens(phrase)
    if not target or not words:
        return None
    flat: list[tuple[str, int]] = []
    for idx in range(after, len(words)):
        for tok in tokens(str(words[idx]["text"])):
            flat.append((tok, idx))
    if not flat:
        return None
    n = len(target)
    for i in range(0, len(flat) - n + 1):
        if [flat[j][0] for j in range(i, i + n)] == target:
            return flat[i][1], flat[i + n - 1][1]

    # Score each window by how many of its words line up with the phrase, out of the longer
    # of the two. A misheard word ("oday" for "today") counts as lining up, so it stays
    # inside the match. On a tie, a window that starts and ends on lined-up words wins, so
    # a stray word from the neighbouring sentence is not pulled in.
    best_key: tuple[float, bool, int] | None = None
    best_span: tuple[int, int] | None = None
    slack = 1 if n <= 4 else 2
    for size in range(max(1, n - slack), min(len(flat), n + slack) + 1):
        for i in range(0, len(flat) - size + 1):
            window = [flat[j][0] for j in range(i, i + size)]
            count, clean = _line_up(target, window)
            key = (round(count / max(n, size), 6), clean, -abs(size - n))
            if best_key is None or key > best_key:
                best_key, best_span = key, (flat[i][1], flat[i + size - 1][1])
    if best_key is None or best_key[0] < min_ratio:
        return None
    return best_span


def _similar(a: str, b: str) -> bool:
    if a == b:
        return True
    return min(len(a), len(b)) >= 3 and SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.75


def _line_up(target: list[str], window: list[str]) -> tuple[int, bool]:
    """How many window words line up with the phrase, and whether both ends of it do."""
    lined = [False] * len(window)
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, target, window, autojunk=False).get_opcodes():
        if tag == "equal":
            for j in range(j1, j2):
                lined[j] = True
        elif tag == "replace":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                if _similar(target[i], window[j]):
                    lined[j] = True
    return sum(lined), bool(lined[0] and lined[-1])


def apply_fix(words: list[dict[str, Any]], find: str, replace: str) -> list[dict[str, Any]] | None:
    """Replace the words matching `find` with `replace`, sharing out the same time span.

    Returns the new word list, or None when `find` is not in the transcript.
    """
    span = find_span(words, find, min_ratio=0.9)
    if span is None:
        return None
    first, last = span
    start, end = float(words[first]["start"]), float(words[last]["end"])
    new_tokens = replace.split()
    closing = _CLOSING_RE.search(str(words[last]["text"]))
    if new_tokens and closing and not _CLOSING_RE.search(new_tokens[-1]):
        new_tokens[-1] += closing.group(0)  # keep the comma or full stop the old words ended on
    replaced: list[dict[str, Any]] = []
    if new_tokens:
        weights = [max(1, len(t)) for t in new_tokens]
        total = float(sum(weights))
        cursor = start
        for tok, weight in zip(new_tokens, weights):
            length = (end - start) * weight / total
            replaced.append(
                {
                    "text": tok,
                    "start": round(cursor, 3),
                    "end": round(cursor + length, 3),
                    "fixed": True,
                }
            )
            cursor += length
    return [dict(w) for w in words[:first]] + replaced + [dict(w) for w in words[last + 1 :]]


def possible_retakes(sents: list[dict[str, Any]]) -> list[int]:
    """Sentence numbers that look like an earlier attempt at the sentence that follows."""
    flagged: list[int] = []
    for cur, nxt in zip(sents, sents[1:]):
        a, b = tokens(cur["text"]), tokens(nxt["text"])
        if len(a) < 3 or len(b) < 3:
            continue
        head = SequenceMatcher(None, a[:5], b[:5], autojunk=False).ratio()
        if a[:3] == b[:3] or head >= 0.8:
            flagged.append(int(cur["n"]))
    return flagged


_WEAK_ENDINGS = frozenset(
    {"a", "an", "the", "to", "of", "in", "on", "at", "for", "and", "or", "but", "with", "by"}
)


def _chars(chunk: list[dict[str, Any]]) -> int:
    return len(" ".join(str(w["text"]) for w in chunk))


def _split_phrase(
    phrase: list[dict[str, Any]], max_words: int, max_chars: int
) -> list[list[dict[str, Any]]]:
    """Split one phrase into caption chunks that fit and read naturally.

    Every way of cutting the phrase into chunks within the word and character limits is
    weighed, and the cheapest wins: fewer chunks are better, a chunk should not end on a
    word like "the" or "to", and a single stray word is avoided when its neighbours can
    share. A word too long for the limit gets a chunk to itself.
    """
    n = len(phrase)
    best = [0.0] + [float("inf")] * n
    back = [0] * (n + 1)
    for end in range(1, n + 1):
        for size in range(1, min(max_words, end) + 1):
            start = end - size
            chunk = phrase[start:end]
            if size > 1 and _chars(chunk) > max_chars:
                break  # adding more words only makes it longer
            cost = 1.0
            last = tokens(str(chunk[-1]["text"]))
            if end < n and last and last[-1] in _WEAK_ENDINGS:
                cost += 3.0
            if size == 1 and n > 1:
                cost += 1.2
            if best[start] + cost < best[end] - 1e-9:
                best[end], back[end] = best[start] + cost, start
    chunks: list[list[dict[str, Any]]] = []
    end = n
    while end > 0:
        chunks.append(phrase[back[end] : end])
        end = back[end]
    return chunks[::-1]


def build_cues(
    out_words: list[dict[str, Any]],
    *,
    max_words: int = 3,
    max_chars: int = 22,
    pause_break: float = 0.45,
    hold: float = 0.3,
    min_show: float = 0.28,
) -> list[dict[str, Any]]:
    """Group timed output words into caption cues that respect sentence structure.

    A cue never runs past the end of a sentence, a spoken pause or a cut in the content.
    Each phrase is then split into chunks that fit the limits and read naturally.
    `out_words` items need: text, start, end (output seconds) and src (source word index).
    """
    phrases: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for i, word in enumerate(out_words):
        current.append(word)
        nxt = out_words[i + 1] if i + 1 < len(out_words) else None
        text = str(word["text"])
        stop = (
            nxt is None
            or ends_sentence(text)
            or float(nxt["start"]) - float(word["end"]) > pause_break
            or int(nxt["src"]) != int(word["src"]) + 1
            or (soft_break(text) and len(current) >= 2)
        )
        if stop:
            phrases.append(current)
            current = []

    cues: list[dict[str, Any]] = []
    for phrase in phrases:
        for chunk in _split_phrase(phrase, max_words, max_chars):
            cues.append(
                {
                    "start": float(chunk[0]["start"]),
                    "end": float(chunk[-1]["end"]),
                    "words": [
                        {"text": str(w["text"]), "start": float(w["start"]), "end": float(w["end"])}
                        for w in chunk
                    ],
                }
            )

    for i, cue in enumerate(cues):
        next_start = cues[i + 1]["start"] if i + 1 < len(cues) else None
        end = max(cue["end"], cue["start"] + min_show)
        if next_start is None:
            end = max(end, cue["end"] + hold)
        elif next_start - cue["end"] <= hold:
            end = next_start  # run straight into the next cue, no flicker
        else:
            end = max(end, cue["end"] + hold)
        if next_start is not None:
            end = min(end, next_start)
        cue["end"] = round(max(end, cue["start"] + 0.05), 3)
        cue["start"] = round(cue["start"], 3)
        cue["text"] = " ".join(w["text"] for w in cue["words"])
    # A caption that would flash by borrows a little time from the one after it, when
    # that one has time to spare. Being a beat late is easier to read than a flicker.
    for cue, nxt in zip(cues, cues[1:]):
        short_by = min_show - (cue["end"] - cue["start"])
        touching = nxt["start"] - cue["end"] < 0.02
        if short_by > 0 and touching and nxt["end"] - nxt["start"] - short_by >= min_show:
            cue["end"] = round(cue["start"] + min_show, 3)
            nxt["start"] = cue["end"]
    return cues
