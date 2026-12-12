#!/usr/bin/env python3
"""Deterministic recount of the agentcy-skills research dataset (pure Python stdlib)."""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_VIRAL_CSV = REPO_ROOT / "research" / "viral_videos.csv"
DEFAULT_RECOUNT_JSON = REPO_ROOT / "research" / "recount.json"
DEFAULT_FINDINGS_MD = REPO_ROOT / "research" / "findings.md"
DEFAULT_README_MD = REPO_ROOT / "research" / "README.md"

SMALL_ACCOUNT_THRESHOLD = 50_000

COUNTING_RULES: dict[str, str] = {
    "small_account": "follower_count < 50000 (int)",
    "big_account": "follower_count >= 50000 (int)",
    "on_screen_text_in_first_second": 'exact match: value.strip().lower() == "yes"',
    "captions_present": 'value.strip().lower() not in ("", "none", "unknown")',
    "b_roll_or_overlays_present": (
        'non-empty value, not "unknown", and not starting with "no" (case-insensitive); '
        'captures explicit "yes..." rows plus descriptive positive rows'
    ),
    "duration_quartiles": 'statistics.quantiles(values, n=4, method="inclusive")',
    "duration_under_60": "duration_seconds < 60 (strictly under 60 seconds)",
    "zooms_or_punch_ins_present": 'value.strip().lower().startswith("yes")',
    "ending_categories": (
        "non-exclusive case-insensitive substring checks: "
        'punchline_or_emotional ("punchline" or "emotional"), '
        'cta ("cta"), hard_cut ("hard cut"); overlaps are reported explicitly'
    ),
    "format_normalization": 'strip trailing " (new)" suffix when present',
    "anonymized_creator_ordering": (
        "sorted deterministically by (-ordinary_count, -same_format_count, hit_length_position) "
        "so ordering depends only on published aggregate fields and leaks no CSV, follower, "
        "or handle identity"
    ),
}

HOOK_TYPE_ORDER = (
    "question",
    "story open",
    "bold claim",
    "visual surprise",
    "contrarian take",
    "number or result",
)


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    """Load all rows from a UTF-8 CSV file as dictionaries."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV file has no header row: {path}")
        return list(reader)


def normalize_format(raw_format: str) -> str:
    """Normalize format label by stripping a trailing ' (new)' suffix."""
    text = raw_format.strip()
    suffix = " (new)"
    if text.endswith(suffix):
        return text[: -len(suffix)]
    return text


def is_b_roll_present(raw_value: str) -> bool:
    """Return True when b_roll_or_overlays indicates visual inserts/overlays are present."""
    cleaned = raw_value.strip().lower()
    if not cleaned or cleaned == "unknown":
        return False
    return not cleaned.startswith("no")


def is_zoom_present(raw_value: str) -> bool:
    """Return True when zooms_or_punch_ins starts with 'yes' (case-insensitive)."""
    return raw_value.strip().lower().startswith("yes")


def is_ending_punchline_or_emotional(raw_value: str) -> bool:
    """Return True when ending mentions a punchline or emotional line."""
    lowered = raw_value.strip().lower()
    return "punchline" in lowered or "emotional" in lowered


def is_ending_cta(raw_value: str) -> bool:
    """Return True when ending mentions a CTA."""
    return "cta" in raw_value.strip().lower()


def is_ending_hard_cut(raw_value: str) -> bool:
    """Return True when ending mentions a hard cut."""
    return "hard cut" in raw_value.strip().lower()


def _format_number(value: float | int | None) -> str:
    """Format an integer or float cleanly without trailing '.0'."""
    if value is None:
        return "n/a"
    if isinstance(value, int):
        return str(value)
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.1f}"


def compute_duration_stats(durations: list[int]) -> dict[str, Any]:
    """Compute median, inclusive quartiles, min/max, and <60s count for durations."""
    if not durations:
        return {
            "count": 0,
            "min": None,
            "q1": None,
            "median": None,
            "q3": None,
            "max": None,
            "under_60": 0,
        }
    med = float(statistics.median(durations))
    if len(durations) >= 2:
        q1, q2, q3 = statistics.quantiles(durations, n=4, method="inclusive")
    else:
        q1 = q2 = q3 = float(durations[0])
    return {
        "count": len(durations),
        "min": min(durations),
        "q1": float(q1),
        "median": med,
        "q2": float(q2),
        "q3": float(q3),
        "max": max(durations),
        "under_60": sum(1 for d in durations if d < 60),
    }


def _sorted_counter(counter: Counter[str]) -> dict[str, int]:
    """Return a dict sorted by descending count then alphabetically by key."""
    return {key: counter[key] for key in sorted(counter, key=lambda k: (-counter[k], k))}


def _compute_ending_stats(rows: list[dict[str, str]]) -> dict[str, int]:
    """Compute non-exclusive substring ending counts plus overlap breakdown."""
    punchline_or_emotional = 0
    cta = 0
    hard_cut = 0
    overlap_pe_cta = 0
    overlap_pe_hc = 0
    overlap_cta_hc = 0
    overlap_all_three = 0
    matched_any = 0

    for row in rows:
        ending = row.get("ending", "")
        is_pe = is_ending_punchline_or_emotional(ending)
        is_c = is_ending_cta(ending)
        is_hc = is_ending_hard_cut(ending)
        if is_pe:
            punchline_or_emotional += 1
        if is_c:
            cta += 1
        if is_hc:
            hard_cut += 1
        if is_pe and is_c:
            overlap_pe_cta += 1
        if is_pe and is_hc:
            overlap_pe_hc += 1
        if is_c and is_hc:
            overlap_cta_hc += 1
        if is_pe and is_c and is_hc:
            overlap_all_three += 1
        if is_pe or is_c or is_hc:
            matched_any += 1

    return {
        "punchline_or_emotional": punchline_or_emotional,
        "cta": cta,
        "hard_cut": hard_cut,
        "overlap_punchline_or_emotional_and_cta": overlap_pe_cta,
        "overlap_punchline_or_emotional_and_hard_cut": overlap_pe_hc,
        "overlap_cta_and_hard_cut": overlap_cta_hc,
        "overlap_all_three": overlap_all_three,
        "matched_any_top_three": matched_any,
        "other": len(rows) - matched_any,
    }


def recount_hits(rows: list[dict[str, str]]) -> dict[str, Any]:
    """Recompute all summary statistics from the viral_videos.csv rows."""
    small_rows = [r for r in rows if int(r["follower_count"]) < SMALL_ACCOUNT_THRESHOLD]
    big_rows = [r for r in rows if int(r["follower_count"]) >= SMALL_ACCOUNT_THRESHOLD]

    platforms_all = _sorted_counter(Counter(r["platform"].strip() for r in rows))
    platforms_small = _sorted_counter(Counter(r["platform"].strip() for r in small_rows))

    small_multiples = [
        int(r["views"]) / int(r["follower_count"])
        for r in small_rows
        if int(r["follower_count"]) > 0
    ]
    small_median_multiple = (
        round(float(statistics.median(small_multiples)), 2) if small_multiples else None
    )

    def _caption_counts(subset: list[dict[str, str]]) -> dict[str, int]:
        standard = sum(1 for r in subset if r["captions"].strip().lower() == "standard")
        word_by_word = sum(
            1 for r in subset if r["captions"].strip().lower() == "word-by-word highlight"
        )
        none_count = sum(1 for r in subset if r["captions"].strip().lower() == "none")
        present = sum(
            1 for r in subset if r["captions"].strip().lower() not in ("", "none", "unknown")
        )
        return {
            "present": present,
            "standard": standard,
            "word_by_word_highlight": word_by_word,
            "none": none_count,
        }

    def _broll_counts(subset: list[dict[str, str]]) -> dict[str, int]:
        present_vals = [
            r["b_roll_or_overlays"].strip()
            for r in subset
            if is_b_roll_present(r["b_roll_or_overlays"])
        ]
        explicit_yes = sum(1 for v in present_vals if v.lower().startswith("yes"))
        descriptive_positive = len(present_vals) - explicit_yes
        return {
            "present": len(present_vals),
            "explicit_yes_prefix": explicit_yes,
            "descriptive_positive": descriptive_positive,
            "absent": len(subset) - len(present_vals),
        }

    def _pace_counts(subset: list[dict[str, str]]) -> dict[str, int]:
        counts = Counter(r["pace"].strip().lower() for r in subset)
        return {
            "slow": counts.get("slow", 0),
            "medium": counts.get("medium", 0),
            "fast": counts.get("fast", 0),
        }

    # Hook types ordered consistently
    hook_all_counter = Counter(r["hook_type"].strip().lower() for r in rows)
    hook_small_counter = Counter(r["hook_type"].strip().lower() for r in small_rows)
    seen_hook_types = list(HOOK_TYPE_ORDER) + sorted(
        k for k in (set(hook_all_counter) | set(hook_small_counter)) if k not in HOOK_TYPE_ORDER
    )
    hook_types_all = {k: hook_all_counter.get(k, 0) for k in seen_hook_types}
    hook_types_small = {k: hook_small_counter.get(k, 0) for k in seen_hook_types}

    # Formats normalized
    rows_by_format: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        rows_by_format[normalize_format(row["format"])].append(row)

    format_counts_all = _sorted_counter(Counter(normalize_format(r["format"]) for r in rows))
    format_counts_small = _sorted_counter(
        Counter(normalize_format(r["format"]) for r in small_rows)
    )

    small_top_three = [
        {"format": fmt, "count": cnt}
        for fmt, cnt in list(format_counts_small.items())[:3]
    ]

    formats_ge_5: list[dict[str, Any]] = []
    formats_lt_5: list[dict[str, Any]] = []
    for fmt, fmt_rows in sorted(rows_by_format.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        sm_count = sum(1 for r in fmt_rows if int(r["follower_count"]) < SMALL_ACCOUNT_THRESHOLD)
        if len(fmt_rows) >= 5:
            fmt_durations = [int(r["duration_seconds"]) for r in fmt_rows]
            fmt_caps = _caption_counts(fmt_rows)
            fmt_broll = _broll_counts(fmt_rows)
            fmt_hooks = _sorted_counter(Counter(r["hook_type"].strip().lower() for r in fmt_rows))
            fmt_endings = _compute_ending_stats(fmt_rows)
            formats_ge_5.append(
                {
                    "format": fmt,
                    "count": len(fmt_rows),
                    "small_account_count": sm_count,
                    "median_duration_seconds": float(statistics.median(fmt_durations)),
                    "captions_present": fmt_caps["present"],
                    "captions_standard": fmt_caps["standard"],
                    "captions_word_by_word_highlight": fmt_caps["word_by_word_highlight"],
                    "b_roll_or_overlays_present": fmt_broll["present"],
                    "hook_types": fmt_hooks,
                    "endings": {
                        "punchline_or_emotional": fmt_endings["punchline_or_emotional"],
                        "cta": fmt_endings["cta"],
                        "hard_cut": fmt_endings["hard_cut"],
                    },
                }
            )
        else:
            formats_lt_5.append(
                {
                    "format": fmt,
                    "count": len(fmt_rows),
                    "small_account_count": sm_count,
                }
            )

    return {
        "total_rows": len(rows),
        "platforms": platforms_all,
        "small_accounts": {
            "threshold_lt": SMALL_ACCOUNT_THRESHOLD,
            "video_count": len(small_rows),
            "unique_creators": len({r["creator_handle"].strip() for r in small_rows}),
            "platforms": platforms_small,
            "median_views_to_followers_multiple": small_median_multiple,
        },
        "big_accounts": {
            "threshold_ge": SMALL_ACCOUNT_THRESHOLD,
            "video_count": len(big_rows),
            "unique_creators": len({r["creator_handle"].strip() for r in big_rows}),
        },
        "on_screen_text_in_first_second": {
            "all_yes": sum(
                1 for r in rows if r["on_screen_text_in_first_second"].strip().lower() == "yes"
            ),
            "small_yes": sum(
                1
                for r in small_rows
                if r["on_screen_text_in_first_second"].strip().lower() == "yes"
            ),
        },
        "captions": {
            "all": _caption_counts(rows),
            "small": _caption_counts(small_rows),
            "none_by_account_size": {
                "big_accounts_ge_50k": sum(
                    1 for r in big_rows if r["captions"].strip().lower() == "none"
                ),
                "small_accounts_lt_50k": sum(
                    1 for r in small_rows if r["captions"].strip().lower() == "none"
                ),
            },
        },
        "b_roll_or_overlays": {
            "all": _broll_counts(rows),
            "small": _broll_counts(small_rows),
        },
        "pace": {
            "all": _pace_counts(rows),
            "small": _pace_counts(small_rows),
        },
        "duration_seconds": {
            "all": compute_duration_stats([int(r["duration_seconds"]) for r in rows]),
            "small": compute_duration_stats([int(r["duration_seconds"]) for r in small_rows]),
        },
        "zooms_or_punch_ins": {
            "all_yes": sum(1 for r in rows if is_zoom_present(r["zooms_or_punch_ins"])),
            "small_yes": sum(1 for r in small_rows if is_zoom_present(r["zooms_or_punch_ins"])),
        },
        "ending": {
            "all": _compute_ending_stats(rows),
            "small": _compute_ending_stats(small_rows),
        },
        "hook_type": {
            "all": hook_types_all,
            "small": hook_types_small,
        },
        "format": {
            "all": format_counts_all,
            "small": format_counts_small,
            "small_account_top_cluster": {
                "formats": small_top_three,
                "total": sum(item["count"] for item in small_top_three),
                "of_small_accounts": len(small_rows),
            },
            "formats_ge_5": formats_ge_5,
            "formats_lt_5": formats_lt_5,
        },
        "niche": {
            "all": _sorted_counter(Counter(r["niche"].strip() for r in rows)),
            "small": _sorted_counter(Counter(r["niche"].strip() for r in small_rows)),
        },
    }


def _creator_label(index: int) -> str:
    """Return anonymized label 'Creator A'..'Creator Z', then 'Creator 27'.."""
    if index < 26:
        return f"Creator {chr(ord('A') + index)}"
    return f"Creator {index + 1}"


def recount_ordinary(
    hit_rows: list[dict[str, str]],
    ordinary_rows: list[dict[str, str]],
) -> dict[str, Any]:
    """Compute anonymized hit-vs-ordinary aggregates without leaking handles, URLs, or durations."""
    hits_by_url = {r["url"].strip(): r for r in hit_rows}

    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    creator_to_hit: dict[str, str] = {}
    for row in ordinary_rows:
        handle = row["creator_handle"].strip()
        paired_url = row["paired_viral_url"].strip()
        if paired_url not in hits_by_url:
            raise ValueError(
                f"Ordinary row references paired_viral_url not found in viral CSV: {paired_url}"
            )
        hit = hits_by_url[paired_url]
        hit_handle = hit["creator_handle"].strip()
        if handle.lower() != hit_handle.lower():
            raise ValueError(
                f"Ordinary row creator_handle ({handle!r}) does not match paired hit "
                f"creator_handle ({hit_handle!r}) for {paired_url}"
            )
        norm_handle = handle.lower()
        if norm_handle in creator_to_hit and creator_to_hit[norm_handle] != paired_url:
            raise ValueError(
                f"Creator {handle!r} references multiple paired hits: "
                f"{creator_to_hit[norm_handle]} and {paired_url}"
            )
        creator_to_hit[norm_handle] = paired_url
        grouped[(handle, paired_url)].append(row)

    paired_hits = [hits_by_url[paired_url] for (_handle, paired_url) in grouped]

    def _text_counts(subset: list[dict[str, str]]) -> dict[str, int]:
        yes_c = sum(
            1 for r in subset if r["on_screen_text_in_first_second"].strip().lower() == "yes"
        )
        no_c = sum(1 for r in subset if r["on_screen_text_in_first_second"].strip().lower() == "no")
        unk_c = len(subset) - yes_c - no_c
        return {"yes": yes_c, "no": no_c, "not_checked": unk_c}

    def _cap_counts(subset: list[dict[str, str]]) -> dict[str, int]:
        standard = sum(1 for r in subset if r["captions"].strip().lower() == "standard")
        wbw = sum(1 for r in subset if r["captions"].strip().lower() == "word-by-word highlight")
        none_c = sum(1 for r in subset if r["captions"].strip().lower() == "none")
        unk_c = sum(1 for r in subset if r["captions"].strip().lower() in ("", "unknown"))
        present = standard + wbw
        return {
            "present": present,
            "standard": standard,
            "word_by_word_highlight": wbw,
            "none": none_c,
            "not_checked": unk_c,
        }

    def _broll_counts_ord(subset: list[dict[str, str]]) -> dict[str, int]:
        present = 0
        no_c = 0
        unk_c = 0
        for row in subset:
            val = row["b_roll_or_overlays"].strip().lower()
            if not val or val == "unknown":
                unk_c += 1
            elif val.startswith("no"):
                no_c += 1
            else:
                present += 1
        return {"present": present, "no": no_c, "not_checked": unk_c}

    longer_all = 0
    shorter_all = 0
    within_all = 0
    sf_creators = 0
    sf_longer = 0
    sf_shorter = 0
    sf_within = 0
    same_format_total = 0
    different_caption_style_controls = 0
    overlay_controls_where_hit_had_none = 0

    raw_creator_summaries: list[tuple[int, int, str]] = []
    for (_handle, paired_url), controls in grouped.items():
        hit = hits_by_url[paired_url]
        hit_dur = int(hit["duration_seconds"])
        hit_fmt = normalize_format(hit["format"])
        hit_cap = hit["captions"].strip().lower()
        hit_cap_known = hit_cap not in ("", "none", "unknown")
        hit_broll_absent = hit["b_roll_or_overlays"].strip().lower().startswith("no")
        ctrl_durs = [int(r["duration_seconds"]) for r in controls]

        for row in controls:
            ord_cap = row["captions"].strip().lower()
            ord_cap_known = ord_cap not in ("", "none", "unknown")
            if hit_cap_known and ord_cap_known and ord_cap != hit_cap:
                different_caption_style_controls += 1
            if hit_broll_absent and is_b_roll_present(row["b_roll_or_overlays"]):
                overlay_controls_where_hit_had_none += 1

        if all(hit_dur > d for d in ctrl_durs):
            position = "longer than all controls"
            longer_all += 1
        elif all(hit_dur < d for d in ctrl_durs):
            position = "shorter than all controls"
            shorter_all += 1
        else:
            position = "within control range"
            within_all += 1

        sf_controls = [r for r in controls if normalize_format(r["format"]) == hit_fmt]
        sf_count = len(sf_controls)
        same_format_total += sf_count
        if sf_controls:
            sf_creators += 1
            sf_durs = [int(r["duration_seconds"]) for r in sf_controls]
            if all(hit_dur > d for d in sf_durs):
                sf_longer += 1
            elif all(hit_dur < d for d in sf_durs):
                sf_shorter += 1
            else:
                sf_within += 1

        raw_creator_summaries.append((len(controls), sf_count, position))

    # Deterministic, non-identifying ordering derived strictly from published columns.
    raw_creator_summaries.sort(key=lambda item: (-item[0], -item[1], item[2]))

    anonymized_creators = [
        {
            "label": _creator_label(idx),
            "ordinary_count": ord_count,
            "same_format_count": sf_count,
            "hit_length_position": position,
        }
        for idx, (ord_count, sf_count, position) in enumerate(raw_creator_summaries)
    ]

    return {
        "paired_creators": len(grouped),
        "ordinary_videos": len(ordinary_rows),
        "same_format_ordinary_videos": same_format_total,
        "on_screen_text_in_first_second": {
            "hits": _text_counts(paired_hits),
            "ordinary": _text_counts(ordinary_rows),
        },
        "captions": {
            "hits": _cap_counts(paired_hits),
            "ordinary": _cap_counts(ordinary_rows),
        },
        "b_roll_or_overlays": {
            "hits": _broll_counts_ord(paired_hits),
            "ordinary": _broll_counts_ord(ordinary_rows),
        },
        "within_creator_differences": {
            "different_caption_style_controls": different_caption_style_controls,
            "overlay_controls_where_hit_had_none": overlay_controls_where_hit_had_none,
        },
        "hook_first_line_known_ordinary": sum(
            1 for r in ordinary_rows if r["hook_first_line"].strip().lower() not in ("", "unknown")
        ),
        "hook_type_known_ordinary": sum(
            1 for r in ordinary_rows if r["hook_type"].strip().lower() not in ("", "unknown")
        ),
        "length_direction": {
            "longer_than_all_controls": longer_all,
            "shorter_than_all_controls": shorter_all,
            "within_control_range": within_all,
        },
        "same_format_length_direction": {
            "creators_with_same_format_control": sf_creators,
            "longer_than_all_controls": sf_longer,
            "shorter_than_all_controls": sf_shorter,
            "within_control_range": sf_within,
        },
        "anonymized_creators": anonymized_creators,
    }


def build_recount_payload(
    hit_rows: list[dict[str, str]],
    ordinary_rows: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Build the full deterministic recount payload."""
    payload: dict[str, Any] = {
        "rules": COUNTING_RULES,
        "hits": recount_hits(hit_rows),
    }
    if ordinary_rows is not None:
        payload["hit_vs_ordinary"] = recount_ordinary(hit_rows, ordinary_rows)
    return payload


def serialize_recount_json(payload: dict[str, Any]) -> str:
    """Serialize payload deterministically to formatted JSON with trailing newline."""
    return json.dumps(payload, indent=2) + "\n"


def render_findings_markdown(payload: dict[str, Any]) -> str:
    """Deterministically render research/findings.md from the recounted JSON payload."""
    hits = payload["hits"]
    total = hits["total_rows"]
    small = hits["small_accounts"]
    big = hits["big_accounts"]
    small_n = small["video_count"]
    ig_count = hits["platforms"].get("Instagram", 0)
    x_count = hits["platforms"].get("X", 0)
    small_ig = small["platforms"].get("Instagram", 0)
    small_x = small["platforms"].get("X", 0)

    text_all = hits["on_screen_text_in_first_second"]["all_yes"]
    text_small = hits["on_screen_text_in_first_second"]["small_yes"]

    caps_all = hits["captions"]["all"]
    caps_small = hits["captions"]["small"]
    caps_none_big = hits["captions"]["none_by_account_size"]["big_accounts_ge_50k"]
    caps_none_small = hits["captions"]["none_by_account_size"]["small_accounts_lt_50k"]

    broll_all = hits["b_roll_or_overlays"]["all"]
    broll_small = hits["b_roll_or_overlays"]["small"]

    pace_all = hits["pace"]["all"]
    pace_small = hits["pace"]["small"]

    dur_all = hits["duration_seconds"]["all"]
    dur_small = hits["duration_seconds"]["small"]

    zooms_all = hits["zooms_or_punch_ins"]["all_yes"]
    zooms_small = hits["zooms_or_punch_ins"]["small_yes"]

    end_all = hits["ending"]["all"]
    end_small = hits["ending"]["small"]

    small_cluster = hits["format"]["small_account_top_cluster"]
    cluster_parts = ", ".join(
        f"{item['format'].lower()} ({item['count']})" for item in small_cluster["formats"]
    )

    lines: list[str] = [
        "# Research findings",
        "",
        "Generated deterministically by `research/scripts/recount.py` from "
        "[`research/viral_videos.csv`](viral_videos.csv) and "
        "[`research/recount.json`](recount.json). Do not edit counts by hand; rerun "
        "`research/scripts/recount.py` after any dataset update.",
        "",
        "For collection methodology and dataset weaknesses, see [`METHOD.md`](METHOD.md). "
        "For the paired comparison against the same creators' ordinary videos, see "
        "[`hit_vs_ordinary.md`](hit_vs_ordinary.md).",
        "",
        "## 1. Dataset overview",
        "",
        f"- **Total viral videos:** {total} ({ig_count} Instagram, {x_count} X).",
        f"- **Small accounts (under {small['threshold_lt']:,} followers):** "
        f"{small_n} videos across {small['unique_creators']} unique creators "
        f"({small_ig} Instagram, {small_x} X).",
        f"- **Larger accounts ({big['threshold_ge']:,} followers or more):** "
        f"{big['video_count']} videos across {big['unique_creators']} unique creators.",
    ]
    if small["median_views_to_followers_multiple"] is not None:
        lines.append(
            "- **Small-account reach multiple:** median "
            f"{small['median_views_to_followers_multiple']:.2f}x current follower count."
        )

    lines.extend(
        [
            "",
            f"## 2. Core counts across the {total} viral videos",
            "",
            f"| Signal | All videos (n = {total}) | Small accounts <50k (n = {small_n}) | Notes |",
            "| --- | --- | --- | --- |",
            f"| On-screen text in first second | {text_all} of {total} | "
            f"{text_small} of {small_n} | Strongest pattern in small accounts |",
            f"| Captions burned in | {caps_all['present']} of {total} | "
            f"{caps_small['present']} of {small_n} | "
            f"Plain (`standard`): {caps_all['standard']}; "
            f"word-by-word highlight: {caps_all['word_by_word_highlight']} |",
            f"| No captions (`none`) | {caps_all['none']} of {total} | "
            f"{caps_none_small} of {small_n} | "
            f"{caps_none_big} of the {caps_all['none']} uncaptioned videos are from "
            "accounts >=50k |",
            f"| B-roll, inserts, or overlays | {broll_all['present']} of {total} | "
            f"{broll_small['present']} of {small_n} | "
            f"{broll_all['explicit_yes_prefix']} explicit `yes...` rows + "
            f"{broll_all['descriptive_positive']} descriptive positive rows |",
            f"| Fast pace (<=2s average shot) | {pace_all['fast']} of {total} | "
            f"{pace_small['fast']} of {small_n} | "
            f"Slow: {pace_all['slow']}, medium: {pace_all['medium']} "
            "(auto scene detection under-counts jump cuts) |",
            f"| Length (median, middle half) | {_format_number(dur_all['median'])}s "
            f"({_format_number(dur_all['q1'])} to {_format_number(dur_all['q3'])}s) | "
            f"{_format_number(dur_small['median'])}s "
            f"({_format_number(dur_small['q1'])} to {_format_number(dur_small['q3'])}s) | "
            'Inclusive quartiles (`method="inclusive"`) |',
            f"| Under 60 seconds (`< 60`) | {dur_all['under_60']} of {total} | "
            f"{dur_small['under_60']} of {small_n} | Strictly less than 60s |",
            f"| Punch-in zooms | {zooms_all} of {total} | {zooms_small} of {small_n} | "
            'Values starting with `"yes"` |',
            f"| Ending: punchline or emotional line | "
            f"{end_all['punchline_or_emotional']} of {total} | "
            f"{end_small['punchline_or_emotional']} of {small_n} | "
            "Non-exclusive substring match |",
            f"| Ending: call to action (`CTA`) | {end_all['cta']} of {total} | "
            f"{end_small['cta']} of {small_n} | Non-exclusive substring match |",
            f"| Ending: hard cut | {end_all['hard_cut']} of {total} | "
            f"{end_small['hard_cut']} of {small_n} | Non-exclusive substring match |",
            "",
            "Ending categories are non-exclusive substring matches, not a disjoint partition: "
            f"{end_all['overlap_punchline_or_emotional_and_cta']} video matches both "
            "punchline/emotional line and CTA, "
            f"{end_all['matched_any_top_three']} of {total} match at least one of these three "
            f"categories, and {end_all['other']} use other endings (such as cliffhangers, key "
            "takeaway lines, or open questions).",
            "",
            "## 3. Explicit counting rules",
            "",
            "Every number above is recomputed by `research/scripts/recount.py` using these "
            "exact rules:",
            "",
            "- **Small vs larger accounts:** `int(follower_count) < 50000` versus `>= 50000`.",
            '- **First-second text:** `on_screen_text_in_first_second == "yes"` '
            "(case-insensitive).",
            '- **Captions present:** `captions != "none"` (separating `standard` from '
            "`word-by-word highlight`).",
            "- **B-roll or overlays present:** non-empty `b_roll_or_overlays` value that is not "
            '`"unknown"` and does not start with `"no"` (case-insensitive). In this '
            f"{total}-video dataset, this counts "
            f'{broll_all["explicit_yes_prefix"]} `"yes..."` rows plus '
            f'{broll_all["descriptive_positive"]} descriptive positive rows '
            f'(total {broll_all["present"]}).',
            '- **Duration quartiles:** `statistics.quantiles(durations, n=4, method="inclusive")` '
            "for Q1, Q2, and Q3; under-60 count is strictly `duration_seconds < 60`.",
            '- **Zooms or punch-ins:** `zooms_or_punch_ins` starts with `"yes"` '
            "(case-insensitive).",
            '- **Endings:** case-insensitive substring matches for `"punchline"` or `"emotional"`, '
            '`"cta"`, and `"hard cut"`. Overlaps are tracked and reported above.',
            '- **Format names:** normalized by stripping a trailing `" (new)"` suffix.',
            "",
            "## 4. Hook types",
            "",
            f"| Hook type | All videos (n = {total}) | Small accounts <50k (n = {small_n}) |",
            "| --- | --- | --- |",
        ]
    )

    for hook_type, count_all in hits["hook_type"]["all"].items():
        count_small = hits["hook_type"]["small"].get(hook_type, 0)
        lines.append(f"| {hook_type} | {count_all} | {count_small} |")

    lines.extend(
        [
            "",
            "## 5. Formats",
            "",
            "### Small-account format cluster",
            "",
            f"Small-account breakouts cluster in three formats: {cluster_parts}. "
            f"Together those three account for {small_cluster['total']} of "
            f"{small_cluster['of_small_accounts']} small-account videos.",
            "",
            "### Formats with 5 or more videos",
            "",
            "| Format | All (n) | Small (<50k) | Median length | Captions (word-by-word) | "
            "B-roll / overlays | Top hook type | Endings (punchline/emotional / CTA / hard cut) |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for fmt in hits["format"]["formats_ge_5"]:
        top_hook_name, top_hook_count = next(iter(fmt["hook_types"].items()))
        endings = fmt["endings"]
        lines.append(
            f"| {fmt['format']} | {fmt['count']} | {fmt['small_account_count']} | "
            f"{_format_number(fmt['median_duration_seconds'])}s | "
            f"{fmt['captions_present']} of {fmt['count']} "
            f"({fmt['captions_word_by_word_highlight']}) | "
            f"{fmt['b_roll_or_overlays_present']} of {fmt['count']} | "
            f"{top_hook_name} ({top_hook_count}) | "
            f"{endings['punchline_or_emotional']} / {endings['cta']} / {endings['hard_cut']} |"
        )

    lines.extend(
        [
            "",
            "### Formats with fewer than 5 videos (seen, too few to make rules)",
            "",
        ]
    )
    for fmt in hits["format"]["formats_lt_5"]:
        lines.append(
            f"- {fmt['format']}: {fmt['count']} "
            f"({fmt['small_account_count']} small-account)"
        )

    if "hit_vs_ordinary" in payload:
        hvo = payload["hit_vs_ordinary"]
        pc = hvo["paired_creators"]
        ov = hvo["ordinary_videos"]
        ld = hvo["length_direction"]
        t_h = hvo["on_screen_text_in_first_second"]["hits"]
        t_o = hvo["on_screen_text_in_first_second"]["ordinary"]
        c_h = hvo["captions"]["hits"]
        c_o = hvo["captions"]["ordinary"]
        b_h = hvo["b_roll_or_overlays"]["hits"]
        b_o = hvo["b_roll_or_overlays"]["ordinary"]
        lines.extend(
            [
                "",
                "## 6. Hit versus ordinary summary",
                "",
                "**Headline finding: no edit separated a creator's hit from their ordinary "
                "videos.** "
                f"Across {pc} paired small creators and {ov} ordinary Instagram Reels "
                "(compared only against each creator's own hit), no observed edit consistently "
                "separated breakout hits from ordinary uploads:",
                "",
                f"- **First-second text:** {t_h['yes']} of {pc} hits vs "
                f"{t_o['yes']} yes, {t_o['no']} no, {t_o['not_checked']} not checked in ordinary "
                "videos.",
                f"- **Captions:** {c_h['present']} of {pc} hits vs "
                f"{c_o['present']} yes, {c_o['none']} no, {c_o['not_checked']} not checked in "
                "ordinary videos.",
                f"- **B-roll or overlays:** {b_h['present']} of {pc} hits vs "
                f"{b_o['present']} yes, {b_o['no']} no, {b_o['not_checked']} not checked in "
                "ordinary videos.",
                f"- **Length direction:** {ld['longer_than_all_controls']} of {pc} hits were "
                f"longer than every control from that creator, {ld['shorter_than_all_controls']} "
                f"were shorter than every control, and {ld['within_control_range']} fell within "
                "the control range.",
                "",
                "Full anonymized breakdown and coverage caveats are in "
                "[`hit_vs_ordinary.md`](hit_vs_ordinary.md).",
            ]
        )

    lines.extend(
        [
            "",
            "## 7. Interpretation (not a measured causal result)",
            "",
            "This section is an interpretation of the counts above, not a measured causal finding:",
            "",
            "- **Baseline packaging looks like table stakes for small accounts.** Almost every "
            "small-account breakout in the dataset used first-second on-screen text, burned-in "
            "captions, and visual inserts or overlays, and where checked the paired creators used "
            "those baseline elements on their ordinary videos too.",
            "- **Editing alone does not explain why one post breaks out.** Because no observed "
            "edit consistently separated hits from ordinary videos by the same creators, this "
            "dataset does not support any claim that an edit causes virality. The difference "
            "likely sits in the topic, premise, and opening line, which remains an unmeasured "
            "hypothesis in this dataset.",
            "- **Weaknesses matter.** The videos were gathered by AI agents, not randomly sampled, "
            f"{big['video_count']} of {total} come from accounts with 50k or more followers, "
            "automatic scene detection under-counts jump cuts, music estimates are unreliable, "
            "and frame-accurate timing was not measured. "
            "Read [`METHOD.md`](METHOD.md) before drawing stronger conclusions.",
            "",
        ]
    )

    return "\n".join(lines)


def render_readme_hit_vs_ordinary_table(payload: dict[str, Any]) -> str:
    """Render the README hit-vs-ordinary comparison table from recount payload."""
    hvo = payload.get("hit_vs_ordinary")
    if not hvo:
        raise ValueError("Payload has no 'hit_vs_ordinary' data for README table rendering")
    pc = hvo["paired_creators"]
    ov = hvo["ordinary_videos"]
    t_h = hvo["on_screen_text_in_first_second"]["hits"]
    t_o = hvo["on_screen_text_in_first_second"]["ordinary"]
    c_h = hvo["captions"]["hits"]
    c_o = hvo["captions"]["ordinary"]
    b_h = hvo["b_roll_or_overlays"]["hits"]
    b_o = hvo["b_roll_or_overlays"]["ordinary"]
    return "\n".join(
        [
            f"| Edit | Hits ({pc}) | Ordinary ({ov}) |",
            "| --- | --- | --- |",
            f"| Text in first second | {t_h['yes']} | "
            f"{t_o['yes']} yes, {t_o['no']} no, {t_o['not_checked']} not checked |",
            f"| Captions | {c_h['present']} | "
            f"{c_o['present']} yes, {c_o['none']} no, {c_o['not_checked']} not checked |",
            f"| B-roll or overlays | {b_h['present']} | "
            f"{b_o['present']} yes, {b_o['no']} no, {b_o['not_checked']} not checked |",
        ]
    )


def render_readme_summary_stats(payload: dict[str, Any]) -> str:
    """Render the README key dataset counts summary from recount payload."""
    h = payload["hits"]
    total = h["total_rows"]
    small_n = h["small_accounts"]["video_count"]
    dur_all = h["duration_seconds"]["all"]
    dur_small = h["duration_seconds"]["small"]
    return "\n".join(
        [
            f"- **Dataset size:** {total} viral videos "
            f"({h['platforms'].get('Instagram', 0)} Instagram, {h['platforms'].get('X', 0)} X), "
            f"including {small_n} from accounts under 50k followers.",
            f"- **On-screen text in first second:** "
            f"{h['on_screen_text_in_first_second']['all_yes']} of {total} "
            f"({h['on_screen_text_in_first_second']['small_yes']} of {small_n} small accounts).",
            f"- **Captions burned in:** {h['captions']['all']['present']} of {total} "
            f"({h['captions']['small']['present']} of {small_n} small accounts; "
            f"{h['captions']['all']['standard']} plain vs "
            f"{h['captions']['all']['word_by_word_highlight']} word-by-word highlight).",
            f"- **B-roll, inserts, or overlays:** {h['b_roll_or_overlays']['all']['present']} "
            f"of {total} ({h['b_roll_or_overlays']['small']['present']} of {small_n} small "
            "accounts).",
            f"- **Length:** median {_format_number(dur_all['median'])}s "
            f"(middle half {_format_number(dur_all['q1'])} to {_format_number(dur_all['q3'])}s); "
            f"small accounts median {_format_number(dur_small['median'])}s "
            f"({_format_number(dur_small['q1'])} to {_format_number(dur_small['q3'])}s).",
        ]
    )


README_BLOCK_RENDERERS = {
    "RECOUNT_HIT_VS_ORDINARY_TABLE": render_readme_hit_vs_ordinary_table,
    "RECOUNT_SUMMARY_STATS": render_readme_summary_stats,
}


def update_readme_markdown(readme_text: str, payload: dict[str, Any]) -> tuple[str, list[str]]:
    """Replace marked recount blocks in a README string; return (updated_text, block_names)."""
    updated = readme_text
    replaced: list[str] = []
    for name, renderer in README_BLOCK_RENDERERS.items():
        begin_marker = f"<!-- BEGIN:{name} -->"
        end_marker = f"<!-- END:{name} -->"
        pattern = re.compile(
            re.escape(begin_marker) + r".*?" + re.escape(end_marker),
            re.DOTALL,
        )
        if pattern.search(updated):
            block_content = renderer(payload)
            replacement = f"{begin_marker}\n{block_content}\n{end_marker}"
            updated = pattern.sub(lambda _m, rep=replacement: rep, updated)
            replaced.append(name)
    return updated, replaced


def check_readme_markdown(
    readme_path: Path,
    payload: dict[str, Any],
    require_all_blocks: bool = False,
) -> list[str]:
    """Verify marked recount blocks in README match recount output byte-for-byte."""
    if not readme_path.is_file():
        return [f"Missing README file for --check: {readme_path}"]
    raw = readme_path.read_text(encoding="utf-8")
    expected, blocks = update_readme_markdown(raw, payload)
    if not blocks:
        return [
            f"{readme_path} contains no marked recount blocks "
            f"({', '.join(sorted(README_BLOCK_RENDERERS))})"
        ]
    if require_all_blocks:
        missing = sorted(set(README_BLOCK_RENDERERS) - set(blocks))
        if missing:
            return [
                f"{readme_path} is missing required marked recount blocks: {', '.join(missing)}"
            ]
    if raw != expected:
        return [
            f"{readme_path} marked recount blocks ({', '.join(blocks)}) do not match "
            "recount output; rerun research/scripts/recount.py --write-readme research/README.md"
        ]
    return []


def check_committed_outputs(
    viral_csv: Path,
    recount_json_path: Path,
    findings_md_path: Path,
    ordinary_csv: Path | None = None,
    readme_path: Path | None = None,
    require_all_readme_blocks: bool = False,
) -> list[str]:
    """Verify committed recount.json, findings.md, and optional README blocks match."""
    errors: list[str] = []

    if not recount_json_path.is_file():
        return [f"Missing committed recount JSON: {recount_json_path}"]
    if not findings_md_path.is_file():
        return [f"Missing committed findings markdown: {findings_md_path}"]

    hit_rows = load_csv_rows(viral_csv)
    fresh_hits = recount_hits(hit_rows)

    raw_json = recount_json_path.read_text(encoding="utf-8")
    try:
        committed_payload = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        return [f"Invalid JSON in {recount_json_path}: {exc}"]

    if ordinary_csv is not None:
        ordinary_rows = load_csv_rows(ordinary_csv)
        expected_payload = build_recount_payload(hit_rows, ordinary_rows)
    else:
        expected_payload = {
            "rules": COUNTING_RULES,
            "hits": fresh_hits,
        }
        if "hit_vs_ordinary" in committed_payload:
            expected_payload["hit_vs_ordinary"] = committed_payload["hit_vs_ordinary"]

    expected_json = serialize_recount_json(expected_payload)
    if raw_json != expected_json:
        errors.append(
            f"{recount_json_path} does not match recomputed JSON byte-for-byte; "
            "rerun research/scripts/recount.py"
        )

    raw_findings = findings_md_path.read_text(encoding="utf-8")
    expected_findings = render_findings_markdown(expected_payload)
    if raw_findings != expected_findings:
        errors.append(
            f"{findings_md_path} does not match rendered findings byte-for-byte; "
            "rerun research/scripts/recount.py"
        )

    if readme_path is not None:
        errors.extend(
            check_readme_markdown(
                readme_path,
                expected_payload,
                require_all_blocks=require_all_readme_blocks,
            )
        )

    return errors


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Recompute research dataset counts and generate or verify derived artifacts."
    )
    parser.add_argument(
        "--viral",
        type=Path,
        default=DEFAULT_VIRAL_CSV,
        help="Path to viral_videos.csv (default: research/viral_videos.csv).",
    )
    parser.add_argument(
        "--ordinary",
        type=Path,
        default=None,
        help="Optional local path to ordinary_videos.csv (kept outside the repository).",
    )
    parser.add_argument(
        "--write-json",
        type=Path,
        default=None,
        help="Write recounted JSON payload to this path.",
    )
    parser.add_argument(
        "--write-findings",
        type=Path,
        default=None,
        help="Write rendered findings markdown to this path.",
    )
    parser.add_argument(
        "--write-readme",
        type=Path,
        default=None,
        help="Update marked recount stat blocks inside this markdown file (research/README.md).",
    )
    parser.add_argument(
        "--json-path",
        type=Path,
        default=DEFAULT_RECOUNT_JSON,
        help="Committed recount.json path for --check (default: research/recount.json).",
    )
    parser.add_argument(
        "--findings-path",
        type=Path,
        default=DEFAULT_FINDINGS_MD,
        help="Committed findings.md path for --check (default: research/findings.md).",
    )
    parser.add_argument(
        "--readme-path",
        type=Path,
        default=None,
        help="Markdown file whose marked recount blocks are verified during --check "
        "(default: research/README.md).",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify committed recount.json, findings.md, and marked README blocks match.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)

    if args.check:
        readme_to_check = args.readme_path
        is_default_repo_check = (
            args.viral.resolve() == DEFAULT_VIRAL_CSV.resolve()
            and args.json_path.resolve() == DEFAULT_RECOUNT_JSON.resolve()
            and args.findings_path.resolve() == DEFAULT_FINDINGS_MD.resolve()
        )
        if readme_to_check is None and is_default_repo_check:
            readme_to_check = DEFAULT_README_MD
        errors = check_committed_outputs(
            viral_csv=args.viral,
            recount_json_path=args.json_path,
            findings_md_path=args.findings_path,
            ordinary_csv=args.ordinary,
            readme_path=readme_to_check,
            require_all_readme_blocks=is_default_repo_check,
        )
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print("OK: recount.json, findings.md, and marked README blocks match.")
        return 0

    hit_rows = load_csv_rows(args.viral)
    ordinary_rows = load_csv_rows(args.ordinary) if args.ordinary is not None else None
    payload = build_recount_payload(hit_rows, ordinary_rows)

    # Preserve existing hit_vs_ordinary when regenerating without local ordinary CSV.
    if ordinary_rows is None:
        source_json = (
            args.write_json
            if (args.write_json is not None and args.write_json.is_file())
            else args.json_path
        )
        if source_json.is_file():
            existing = json.loads(source_json.read_text(encoding="utf-8"))
            if "hit_vs_ordinary" in existing:
                payload["hit_vs_ordinary"] = existing["hit_vs_ordinary"]

    if args.write_json is not None:
        args.write_json.parent.mkdir(parents=True, exist_ok=True)
        args.write_json.write_text(serialize_recount_json(payload), encoding="utf-8")

    if args.write_findings is not None:
        args.write_findings.parent.mkdir(parents=True, exist_ok=True)
        args.write_findings.write_text(render_findings_markdown(payload), encoding="utf-8")

    if args.write_readme is not None:
        raw_readme = args.write_readme.read_text(encoding="utf-8")
        updated_readme, blocks = update_readme_markdown(raw_readme, payload)
        if not blocks:
            print(
                f"ERROR: {args.write_readme} contains no marked recount blocks",
                file=sys.stderr,
            )
            return 1
        args.write_readme.write_text(updated_readme, encoding="utf-8")

    if args.write_json is None and args.write_findings is None and args.write_readme is None:
        sys.stdout.write(serialize_recount_json(payload))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
