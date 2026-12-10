#!/usr/bin/env python3
"""Mechanical validator for hook-writer outputs and reel-editor handoff JSON.

Runs with Python standard library only so every agent produces consistent checks.

Usage:
    python3 scripts/check_hooks.py output.md
    python3 scripts/check_hooks.py --handoff hook.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

VALID_HOOK_TYPES = frozenset(
    {
        "question",
        "story open",
        "bold claim",
        "visual surprise",
        "contrarian take",
        "number or result",
    }
)

MAX_HOOK_WORDS = 12
REQUIRED_OPTIONS = 5
MIN_DISTINCT_TYPES = 3
EM_DASH = "\u2014"

_OPTION_HEADER_RE = re.compile(r"^\s*\d+\.\s+\*\*([^*]+)\*\*", re.MULTILINE)
_SPOKEN_HOOK_RE = re.compile(r'^\s*-\s+\*\*Spoken hook\*\*:\s*"([^"]+)"\s*$', re.MULTILINE)
_TITLE_RE = re.compile(r"^\s*-\s+\*\*First-second title\*\*:\s*`?([^`\n]+?)`?\s*$", re.MULTILINE)
_STEP3_HEADING_RE = re.compile(
    r"^##\s+Step\s+3:.*?\bacross\s+(\d+)\s+hook\s+types\b", re.IGNORECASE | re.MULTILINE
)
_JSON_BLOCK_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def count_words(text: str) -> int:
    """Count whitespace-delimited words in a hook line."""
    return len(text.strip().split())


def normalize_hook_type(raw: str) -> str:
    """Normalize a hook type label, stripping parenthetical notes like '(bait test)'."""
    cleaned = re.sub(r"\s*\([^)]*\)", "", raw).strip().lower()
    return cleaned


def validate_handoff_dict(data: object) -> list[str]:
    """Validate the hook-writer -> reel-editor JSON handoff payload."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["handoff JSON must be an object"]

    for key in ("hook_line", "title_text", "hook_type", "ending_note"):
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"handoff field {key!r} must be a non-empty string")

    hook_line = data.get("hook_line")
    if isinstance(hook_line, str) and hook_line.strip():
        wc = count_words(hook_line)
        if wc > MAX_HOOK_WORDS:
            errors.append(
                f"handoff hook_line has {wc} words (maximum {MAX_HOOK_WORDS}): {hook_line!r}"
            )
        if EM_DASH in hook_line:
            errors.append("handoff hook_line contains an em dash")

    hook_type = data.get("hook_type")
    if isinstance(hook_type, str) and hook_type.strip():
        norm = normalize_hook_type(hook_type)
        if norm not in VALID_HOOK_TYPES:
            errors.append(
                f"handoff hook_type {hook_type!r} is not one of: "
                f"{', '.join(sorted(VALID_HOOK_TYPES))}"
            )

    for key in ("title_text", "ending_note"):
        val = data.get(key)
        if isinstance(val, str) and EM_DASH in val:
            errors.append(f"handoff {key} contains an em dash")

    return errors


def validate_markdown_output(text: str) -> list[str]:
    """Validate a complete hook-writer markdown output."""
    errors: list[str] = []
    if EM_DASH in text:
        errors.append("output contains a Unicode em dash (U+2014)")

    step3_split = re.split(r"^##\s+Step\s+3:", text, maxsplit=1, flags=re.MULTILINE)
    if len(step3_split) < 2:
        errors.append("missing '## Step 3:' section")
        return errors

    step3_tail = "## Step 3:" + step3_split[1]
    step4_split = re.split(r"^##\s+Step\s+4:", step3_tail, maxsplit=1, flags=re.MULTILINE)
    step3_body = step4_split[0]

    raw_types = _OPTION_HEADER_RE.findall(step3_body)
    hooks = _SPOKEN_HOOK_RE.findall(step3_body)
    titles = _TITLE_RE.findall(step3_body)

    if len(hooks) != REQUIRED_OPTIONS:
        errors.append(
            f"Step 3 must have exactly {REQUIRED_OPTIONS} spoken hooks, found {len(hooks)}"
        )
    if len(titles) != len(hooks):
        errors.append(
            f"Step 3 title count ({len(titles)}) does not match spoken hook count ({len(hooks)})"
        )
    if len(raw_types) != len(hooks):
        errors.append(
            f"Step 3 option header count ({len(raw_types)}) does not match "
            f"spoken hook count ({len(hooks)})"
        )

    normalized_types: list[str] = []
    for idx, raw_type in enumerate(raw_types, start=1):
        norm = normalize_hook_type(raw_type)
        if norm not in VALID_HOOK_TYPES:
            errors.append(f"Option {idx} has unrecognized hook type {raw_type!r}")
        else:
            normalized_types.append(norm)

    distinct_types = set(normalized_types)
    if len(distinct_types) < MIN_DISTINCT_TYPES:
        errors.append(
            f"Step 3 must span at least {MIN_DISTINCT_TYPES} distinct hook types, "
            f"found {len(distinct_types)}"
        )

    heading_match = _STEP3_HEADING_RE.search(step3_body)
    if heading_match:
        claimed_types = int(heading_match.group(1))
        if claimed_types != len(distinct_types):
            errors.append(
                f"Step 3 heading claims {claimed_types} hook types, "
                f"but options span {len(distinct_types)} distinct types"
            )

    for idx, hook in enumerate(hooks, start=1):
        wc = count_words(hook)
        if wc > MAX_HOOK_WORDS:
            errors.append(
                f"Option {idx} spoken hook has {wc} words (max {MAX_HOOK_WORDS}): {hook!r}"
            )

    for idx, title in enumerate(titles, start=1):
        if not title.strip():
            errors.append(f"Option {idx} has an empty first-second title")

    if "heuristic, not measured" not in text.lower():
        errors.append("output must label the scoring rubric 'heuristic, not measured'")

    json_matches = _JSON_BLOCK_RE.findall(text)
    if not json_matches:
        errors.append("missing fenced ```json handoff block")
    else:
        try:
            payload = json.loads(json_matches[-1])
        except json.JSONDecodeError as exc:
            errors.append(f"invalid JSON in handoff block: {exc}")
        else:
            errors.extend(validate_handoff_dict(payload))

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate hook-writer markdown output or reel-editor handoff JSON."
    )
    parser.add_argument(
        "path",
        type=Path,
        help="Path to a hook-writer markdown file, or JSON file when --handoff is set.",
    )
    parser.add_argument(
        "--handoff",
        action="store_true",
        help="Validate a standalone hook.json handoff file instead of a markdown report.",
    )
    args = parser.parse_args(argv)

    if not args.path.is_file():
        print(f"ERROR: file not found: {args.path}", file=sys.stderr)
        return 2

    text = args.path.read_text(encoding="utf-8")
    if args.handoff:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            print(f"FAIL: {args.path}: invalid JSON: {exc}", file=sys.stderr)
            return 1
        errors = validate_handoff_dict(payload)
    else:
        errors = validate_markdown_output(text)

    if errors:
        print(f"FAIL: {args.path}", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"OK: {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
