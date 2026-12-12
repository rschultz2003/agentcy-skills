"""Unit and consistency tests for research/scripts/recount.py (pure Python stdlib)."""

from __future__ import annotations

import csv
import importlib.util
import json
import re
import statistics
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RECOUNT_SCRIPT = REPO_ROOT / "research" / "scripts" / "recount.py"
COMMITTED_VIRAL_CSV = REPO_ROOT / "research" / "viral_videos.csv"
COMMITTED_RECOUNT_JSON = REPO_ROOT / "research" / "recount.json"
COMMITTED_FINDINGS_MD = REPO_ROOT / "research" / "findings.md"
COMMITTED_HIT_VS_ORDINARY_MD = REPO_ROOT / "research" / "hit_vs_ordinary.md"
COMMITTED_README_MD = REPO_ROOT / "research" / "README.md"


def _load_recount_module():
    spec = importlib.util.spec_from_file_location("recount", RECOUNT_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["recount"] = module
    spec.loader.exec_module(module)
    return module


recount = _load_recount_module()

VIRAL_COLUMNS = [
    "platform",
    "url",
    "creator_handle",
    "follower_count",
    "post_date",
    "niche",
    "format",
    "views",
    "likes",
    "views_read_date",
    "duration_seconds",
    "hook_first_line",
    "hook_type",
    "on_screen_text_in_first_second",
    "captions",
    "caption_style",
    "pace",
    "zooms_or_punch_ins",
    "b_roll_or_overlays",
    "music",
    "ending",
]

ORDINARY_COLUMNS = VIRAL_COLUMNS + [
    "why_it_worked",
    "group",
    "paired_viral_url",
    "creator_typical_views",
    "seconds_to_first_word",
    "cut_count",
    "median_seconds_between_cuts",
    "longest_pause_seconds",
    "words_per_minute",
    "caption_words_on_screen",
    "title_text_duration_seconds",
]


def _make_viral_row(**overrides: str) -> dict[str, str]:
    base = {
        "platform": "Instagram",
        "url": "https://example.com/reel/hit0",
        "creator_handle": "creator_default",
        "follower_count": "12000",
        "post_date": "2026-12-01",
        "niche": "education",
        "format": "Talking head",
        "views": "250000",
        "likes": "15000",
        "views_read_date": "2026-12-10",
        "duration_seconds": "60",
        "hook_first_line": "Why does this happen every single morning?",
        "hook_type": "question",
        "on_screen_text_in_first_second": "yes",
        "captions": "standard",
        "caption_style": "white sentence case, center",
        "pace": "slow",
        "zooms_or_punch_ins": "no",
        "b_roll_or_overlays": "no",
        "music": "unknown",
        "ending": "punchline",
    }
    base.update(overrides)
    return base


def _make_ordinary_row(**overrides: str) -> dict[str, str]:
    base = {col: "unknown" for col in ORDINARY_COLUMNS}
    base.update(
        {
            "platform": "Instagram",
            "url": "https://example.com/reel/ord0",
            "creator_handle": "creator_alpha",
            "follower_count": "12000",
            "post_date": "2026-11-20",
            "niche": "education",
            "format": "Street interview (new)",
            "views": "8000",
            "likes": "250",
            "views_read_date": "2026-12-10",
            "duration_seconds": "50",
            "group": "ordinary",
            "paired_viral_url": "https://example.com/reel/hit_alpha",
            "creator_typical_views": "~12000 (n=12)",
        }
    )
    base.update(overrides)
    return base


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            quoting=csv.QUOTE_ALL,
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _synthetic_viral_rows() -> list[dict[str, str]]:
    """Build a realistic synthetic viral dataset covering edge cases and boundary rules."""
    return [
        # 5 rows of Street interview (normalized from "Street interview (new)") -> n >= 5
        _make_viral_row(
            url="https://example.com/reel/hit_alpha",
            creator_handle="creator_alpha",
            follower_count="10000",
            format="Street interview (new)",
            duration_seconds="70",
            hook_type="question",
            on_screen_text_in_first_second="yes",
            captions="standard",
            pace="medium",
            zooms_or_punch_ins="yes, punch-in close-ups",
            b_roll_or_overlays="yes, sticker pops",
            ending="punchline",
        ),
        _make_viral_row(
            url="https://example.com/reel/hit_beta",
            creator_handle="creator_beta",
            follower_count="20000",
            format="Street interview (new)",
            duration_seconds="40",
            hook_type="story open",
            on_screen_text_in_first_second="yes",
            captions="word-by-word highlight",
            pace="fast",
            zooms_or_punch_ins="no",
            b_roll_or_overlays="no, static camera",
            ending="CTA, audiobook plug then punchline",
        ),
        _make_viral_row(
            url="https://example.com/reel/hit_gamma",
            creator_handle="creator_gamma",
            follower_count="49999",
            format="Street interview (new)",
            duration_seconds="59",
            hook_type="bold claim",
            on_screen_text_in_first_second="yes",
            captions="none",
            pace="slow",
            zooms_or_punch_ins="yes, zoom to reaction",
            b_roll_or_overlays="brief phone screen shot",
            ending="hard cut",
        ),
        _make_viral_row(
            platform="X",
            url="https://example.com/x/hit_delta",
            creator_handle="creator_delta",
            follower_count="50000",  # exact boundary -> big account (>= 50k)
            format="Street interview",
            duration_seconds="60",  # exact boundary -> NOT under 60
            hook_type="visual surprise",
            on_screen_text_in_first_second="no",
            captions="none",
            pace="slow",
            zooms_or_punch_ins="no",
            b_roll_or_overlays="light, floating currency icons",
            ending="emotional line",
        ),
        _make_viral_row(
            platform="X",
            url="https://example.com/x/hit_epsilon",
            creator_handle="creator_epsilon",
            follower_count="250000",
            format="Street interview (new)",
            duration_seconds="95",
            hook_type="contrarian take",
            on_screen_text_in_first_second="yes",
            captions="standard",
            pace="medium",
            zooms_or_punch_ins="no",
            b_roll_or_overlays="inset photo of the subject",
            ending="CTA, follow for part 2",
        ),
        # 1 row in a < 5 format with "other" ending
        _make_viral_row(
            platform="X",
            url="https://example.com/x/hit_zeta",
            creator_handle="creator_zeta",
            follower_count="800000",
            format="Hands-on demo with voiceover (new)",
            duration_seconds="120",
            hook_type="number or result",
            on_screen_text_in_first_second="no",
            captions="word-by-word highlight",
            pace="slow",
            zooms_or_punch_ins="no",
            b_roll_or_overlays="no",
            ending="cliffhanger, part 2 teaser",
        ),
    ]


def _synthetic_ordinary_rows() -> list[dict[str, str]]:
    """Build realistic 32-column synthetic ordinary rows with fake handles and URLs."""
    assert len(ORDINARY_COLUMNS) == 32
    return [
        # creator_alpha: hit=70s, controls=[45, 55, 65] -> longer than all controls (3 ord, 2 sf)
        _make_ordinary_row(
            url="https://example.com/reel/ord_a1",
            creator_handle="creator_alpha",
            paired_viral_url="https://example.com/reel/hit_alpha",
            format="Street interview (new)",
            duration_seconds="45",
            hook_first_line="What is your routine? (on-screen text)",
            hook_type="question",
            on_screen_text_in_first_second="yes",
            captions="standard",
            b_roll_or_overlays="yes, logo pop",
        ),
        _make_ordinary_row(
            url="https://example.com/reel/ord_a2",
            creator_handle="creator_alpha",
            paired_viral_url="https://example.com/reel/hit_alpha",
            format="Street interview (new)",
            duration_seconds="55",
            on_screen_text_in_first_second="unknown",
            captions="standard",
            b_roll_or_overlays="unknown",
        ),
        _make_ordinary_row(
            url="https://example.com/reel/ord_a3",
            creator_handle="creator_alpha",
            paired_viral_url="https://example.com/reel/hit_alpha",
            format="Talking head",
            duration_seconds="65",
            on_screen_text_in_first_second="unknown",
            captions="unknown",
            b_roll_or_overlays="yes, chart insert",
        ),
        # creator_beta: hit=40s, controls=[50, 62] -> shorter than all controls (2 ord, 2 sf)
        _make_ordinary_row(
            url="https://example.com/reel/ord_b1",
            creator_handle="creator_beta",
            paired_viral_url="https://example.com/reel/hit_beta",
            format="Street interview (new)",
            duration_seconds="50",
            hook_first_line="POV: you missed the train (on-screen text)",
            hook_type="story open",
            on_screen_text_in_first_second="yes",
            captions="word-by-word highlight",
            b_roll_or_overlays="no",
        ),
        _make_ordinary_row(
            url="https://example.com/reel/ord_b2",
            creator_handle="creator_beta",
            paired_viral_url="https://example.com/reel/hit_beta",
            format="Street interview (new)",
            duration_seconds="62",
            on_screen_text_in_first_second="no",
            captions="none",
            b_roll_or_overlays="unknown",
        ),
        # creator_gamma: hit=59s, controls=[40, 80] -> within control range (2 ord, 1 sf)
        _make_ordinary_row(
            url="https://example.com/reel/ord_g1",
            creator_handle="creator_gamma",
            paired_viral_url="https://example.com/reel/hit_gamma",
            format="Street interview (new)",
            duration_seconds="40",
            on_screen_text_in_first_second="yes",
            captions="standard",
            b_roll_or_overlays="yes, cutaway",
        ),
        _make_ordinary_row(
            url="https://example.com/reel/ord_g2",
            creator_handle="creator_gamma",
            paired_viral_url="https://example.com/reel/hit_gamma",
            format="Talking head",
            duration_seconds="80",
            on_screen_text_in_first_second="unknown",
            captions="unknown",
            b_roll_or_overlays="unknown",
        ),
    ]


class TestRecountSynthetic(unittest.TestCase):
    """Tests for recount.py pure logic and CLI using realistic synthetic fixtures."""

    def test_hits_recount_edge_cases(self) -> None:
        rows = _synthetic_viral_rows()
        hits = recount.recount_hits(rows)

        self.assertEqual(hits["total_rows"], 6)
        self.assertEqual(hits["platforms"], {"Instagram": 3, "X": 3})
        self.assertEqual(hits["small_accounts"]["video_count"], 3)
        self.assertEqual(hits["small_accounts"]["unique_creators"], 3)
        self.assertEqual(hits["big_accounts"]["video_count"], 3)

        # First-second text
        self.assertEqual(hits["on_screen_text_in_first_second"], {"all_yes": 4, "small_yes": 3})

        # Captions and account-size split for none
        self.assertEqual(
            hits["captions"]["all"],
            {"present": 4, "standard": 2, "word_by_word_highlight": 2, "none": 2},
        )
        self.assertEqual(
            hits["captions"]["none_by_account_size"],
            {"big_accounts_ge_50k": 1, "small_accounts_lt_50k": 1},
        )

        # Descriptive positive b-roll rows counted alongside explicit "yes..." rows
        self.assertEqual(
            hits["b_roll_or_overlays"]["all"],
            {
                "present": 4,
                "explicit_yes_prefix": 1,
                "descriptive_positive": 3,
                "absent": 2,
            },
        )

        # Inclusive quartiles and strictly < 60 boundary (59 counts, 60 does not)
        durations = [70, 40, 59, 60, 95, 120]
        expected_q1, expected_q2, expected_q3 = statistics.quantiles(
            durations, n=4, method="inclusive"
        )
        dur_all = hits["duration_seconds"]["all"]
        self.assertEqual(dur_all["median"], statistics.median(durations))
        self.assertEqual(dur_all["q1"], expected_q1)
        self.assertEqual(dur_all["q2"], expected_q2)
        self.assertEqual(dur_all["q3"], expected_q3)
        self.assertEqual(dur_all["under_60"], 2)

        # Zooms
        self.assertEqual(hits["zooms_or_punch_ins"], {"all_yes": 2, "small_yes": 2})

        # Non-exclusive endings with explicit overlap tracking
        end_all = hits["ending"]["all"]
        self.assertEqual(end_all["punchline_or_emotional"], 3)
        self.assertEqual(end_all["cta"], 2)
        self.assertEqual(end_all["hard_cut"], 1)
        self.assertEqual(end_all["overlap_punchline_or_emotional_and_cta"], 1)
        self.assertEqual(end_all["matched_any_top_three"], 5)
        self.assertEqual(end_all["other"], 1)

        # Format normalization strips " (new)" and splits n >= 5 vs n < 5
        self.assertEqual(len(hits["format"]["formats_ge_5"]), 1)
        self.assertEqual(hits["format"]["formats_ge_5"][0]["format"], "Street interview")
        self.assertEqual(hits["format"]["formats_ge_5"][0]["count"], 5)
        self.assertEqual(len(hits["format"]["formats_lt_5"]), 1)
        self.assertEqual(
            hits["format"]["formats_lt_5"][0]["format"],
            "Hands-on demo with voiceover",
        )

    def test_ordinary_recount_and_privacy(self) -> None:
        hit_rows = _synthetic_viral_rows()
        ord_rows = _synthetic_ordinary_rows()
        hvo = recount.recount_ordinary(hit_rows, ord_rows)

        self.assertEqual(hvo["paired_creators"], 3)
        self.assertEqual(hvo["ordinary_videos"], 7)
        self.assertEqual(hvo["same_format_ordinary_videos"], 5)

        self.assertEqual(
            hvo["on_screen_text_in_first_second"]["ordinary"],
            {"yes": 3, "no": 1, "not_checked": 3},
        )
        self.assertEqual(
            hvo["captions"]["ordinary"],
            {
                "present": 4,
                "standard": 3,
                "word_by_word_highlight": 1,
                "none": 1,
                "not_checked": 2,
            },
        )
        self.assertEqual(
            hvo["b_roll_or_overlays"]["ordinary"],
            {"present": 3, "no": 1, "not_checked": 3},
        )
        self.assertEqual(
            hvo["within_creator_differences"],
            {
                "different_caption_style_controls": 0,
                "overlay_controls_where_hit_had_none": 0,
            },
        )
        self.assertEqual(hvo["hook_first_line_known_ordinary"], 2)
        self.assertEqual(hvo["hook_type_known_ordinary"], 2)

        self.assertEqual(
            hvo["length_direction"],
            {
                "longer_than_all_controls": 1,
                "shorter_than_all_controls": 1,
                "within_control_range": 1,
            },
        )
        # Same-format restricted: gamma's only same-format control is 40s (< hit 59s)
        self.assertEqual(
            hvo["same_format_length_direction"],
            {
                "creators_with_same_format_control": 3,
                "longer_than_all_controls": 2,
                "shorter_than_all_controls": 1,
                "within_control_range": 0,
            },
        )

        # Anonymized rows contain strictly the 4 permitted keys and no handles/URLs/durations
        expected_rows = [
            {
                "label": "Creator A",
                "ordinary_count": 3,
                "same_format_count": 2,
                "hit_length_position": "longer than all controls",
            },
            {
                "label": "Creator B",
                "ordinary_count": 2,
                "same_format_count": 2,
                "hit_length_position": "shorter than all controls",
            },
            {
                "label": "Creator C",
                "ordinary_count": 2,
                "same_format_count": 1,
                "hit_length_position": "within control range",
            },
        ]
        self.assertEqual(hvo["anonymized_creators"], expected_rows)

        serialized = json.dumps(hvo)
        for forbidden in (
            "creator_alpha",
            "creator_beta",
            "creator_gamma",
            "example.com",
            "ord_a1",
        ):
            self.assertNotIn(forbidden, serialized)

    def test_ordinary_recount_rejects_unmatched_paired_url(self) -> None:
        hit_rows = _synthetic_viral_rows()
        bad_ord = [_make_ordinary_row(paired_viral_url="https://example.com/reel/missing")]
        with self.assertRaises(ValueError):
            recount.recount_ordinary(hit_rows, bad_ord)

    def test_ordinary_recount_rejects_creator_referencing_two_paired_hits(self) -> None:
        hit_rows = _synthetic_viral_rows() + [
            _make_viral_row(
                url="https://example.com/reel/hit_alpha_second",
                creator_handle="creator_alpha",
                follower_count="10000",
            )
        ]
        bad_ord = [
            _make_ordinary_row(
                url="https://example.com/reel/ord_a1",
                creator_handle="creator_alpha",
                paired_viral_url="https://example.com/reel/hit_alpha",
            ),
            _make_ordinary_row(
                url="https://example.com/reel/ord_a2",
                creator_handle="creator_alpha",
                paired_viral_url="https://example.com/reel/hit_alpha_second",
            ),
        ]
        with self.assertRaisesRegex(ValueError, "multiple paired hits"):
            recount.recount_ordinary(hit_rows, bad_ord)

    def test_ordinary_within_creator_differences_counts(self) -> None:
        hit_rows = _synthetic_viral_rows()
        ord_rows = [
            # creator_alpha hit has standard captions + overlays present -> different caption style
            _make_ordinary_row(
                url="https://example.com/reel/ord_diff_cap",
                creator_handle="creator_alpha",
                paired_viral_url="https://example.com/reel/hit_alpha",
                captions="word-by-word highlight",
                b_roll_or_overlays="yes, cutaway",
            ),
            # creator_beta hit has word-by-word highlight + overlays "no, static camera"
            # -> both different caption style AND overlay present where hit had none
            _make_ordinary_row(
                url="https://example.com/reel/ord_diff_both",
                creator_handle="creator_beta",
                paired_viral_url="https://example.com/reel/hit_beta",
                captions="standard",
                b_roll_or_overlays="yes, screen recording",
            ),
            # creator_beta unknown/none captions should NOT count as different style
            _make_ordinary_row(
                url="https://example.com/reel/ord_none_cap",
                creator_handle="creator_beta",
                paired_viral_url="https://example.com/reel/hit_beta",
                captions="none",
                b_roll_or_overlays="no",
            ),
            _make_ordinary_row(
                url="https://example.com/reel/ord_unk_cap",
                creator_handle="creator_beta",
                paired_viral_url="https://example.com/reel/hit_beta",
                captions="unknown",
                b_roll_or_overlays="unknown",
            ),
        ]
        hvo = recount.recount_ordinary(hit_rows, ord_rows)
        self.assertEqual(
            hvo["within_creator_differences"],
            {
                "different_caption_style_controls": 2,
                "overlay_controls_where_hit_had_none": 1,
            },
        )

    def test_cli_write_and_check_detects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            viral_path = root / "viral_videos.csv"
            ord_path = root / "ordinary_videos.csv"
            json_path = root / "recount.json"
            findings_path = root / "findings.md"

            _write_csv(viral_path, VIRAL_COLUMNS, _synthetic_viral_rows())
            _write_csv(ord_path, ORDINARY_COLUMNS, _synthetic_ordinary_rows())

            exit_code = recount.main(
                [
                    "--viral",
                    str(viral_path),
                    "--ordinary",
                    str(ord_path),
                    "--write-json",
                    str(json_path),
                    "--write-findings",
                    str(findings_path),
                ]
            )
            self.assertEqual(exit_code, 0)
            self.assertTrue(json_path.is_file())
            self.assertTrue(findings_path.is_file())

            # --check without --ordinary verifies hits section + findings byte-for-byte
            self.assertEqual(
                recount.main(
                    [
                        "--viral",
                        str(viral_path),
                        "--json-path",
                        str(json_path),
                        "--findings-path",
                        str(findings_path),
                        "--check",
                    ]
                ),
                0,
            )

            # Mutating findings.md must cause --check to fail
            original_findings = findings_path.read_text(encoding="utf-8")
            findings_path.write_text(original_findings + "\ndrift\n", encoding="utf-8")
            self.assertNotEqual(
                recount.main(
                    [
                        "--viral",
                        str(viral_path),
                        "--json-path",
                        str(json_path),
                        "--findings-path",
                        str(findings_path),
                        "--check",
                    ]
                ),
                0,
            )
            findings_path.write_text(original_findings, encoding="utf-8")

            # Mutating recount.json hits count must cause --check to fail
            data = json.loads(json_path.read_text(encoding="utf-8"))
            data["hits"]["total_rows"] = 999
            json_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            self.assertNotEqual(
                recount.main(
                    [
                        "--viral",
                        str(viral_path),
                        "--json-path",
                        str(json_path),
                        "--findings-path",
                        str(findings_path),
                        "--check",
                    ]
                ),
                0,
            )


class TestCommittedResearchArtifacts(unittest.TestCase):
    """Verify committed research CSV, JSON, findings, and anonymized comparison stay in sync."""

    def test_committed_viral_csv_schema_and_row_count(self) -> None:
        with COMMITTED_VIRAL_CSV.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            self.assertEqual(reader.fieldnames, VIRAL_COLUMNS)
            self.assertNotIn("why_it_worked", reader.fieldnames or [])
            rows = list(reader)
        self.assertEqual(len(rows), 81)

    def test_committed_recount_check_passes_byte_for_byte(self) -> None:
        self.assertTrue(COMMITTED_README_MD.is_file(), "research/README.md must exist")
        readme_text = COMMITTED_README_MD.read_text(encoding="utf-8")
        for block_name in sorted(recount.README_BLOCK_RENDERERS):
            self.assertIn(
                f"<!-- BEGIN:{block_name} -->",
                readme_text,
                f"research/README.md missing marked recount block {block_name}",
            )
            self.assertIn(
                f"<!-- END:{block_name} -->",
                readme_text,
                f"research/README.md missing closing marker for recount block {block_name}",
            )
        errors = recount.check_committed_outputs(
            viral_csv=COMMITTED_VIRAL_CSV,
            recount_json_path=COMMITTED_RECOUNT_JSON,
            findings_md_path=COMMITTED_FINDINGS_MD,
            readme_path=COMMITTED_README_MD,
        )
        self.assertEqual(errors, [], "\n".join(errors))
        self.assertEqual(recount.main(["--check"]), 0)

    def test_committed_recount_json_hit_vs_ordinary_privacy(self) -> None:
        payload = json.loads(COMMITTED_RECOUNT_JSON.read_text(encoding="utf-8"))
        self.assertIn("hit_vs_ordinary", payload)
        hvo = payload["hit_vs_ordinary"]
        creators = hvo["anonymized_creators"]
        self.assertEqual(len(creators), 17)
        allowed_keys = {"label", "ordinary_count", "same_format_count", "hit_length_position"}
        for idx, entry in enumerate(creators):
            self.assertEqual(set(entry.keys()), allowed_keys)
            self.assertEqual(entry["label"], f"Creator {chr(ord('A') + idx)}")
            self.assertIn(
                entry["hit_length_position"],
                {
                    "longer than all controls",
                    "shorter than all controls",
                    "within control range",
                },
            )

        # Ensure no URLs or public small-account handles leaked into hit_vs_ordinary JSON
        hvo_text = json.dumps(hvo).lower()
        self.assertNotIn("http://", hvo_text)
        self.assertNotIn("https://", hvo_text)
        self.assertNotIn("instagram.com", hvo_text)
        self.assertNotIn("tiktok.com", hvo_text)
        with COMMITTED_VIRAL_CSV.open("r", encoding="utf-8", newline="") as handle:
            small_handles = {
                row["creator_handle"].strip().lower()
                for row in csv.DictReader(handle)
                if int(row["follower_count"]) < 50_000
            }
        for handle in small_handles:
            self.assertNotIn(handle, hvo_text)

    def test_hit_vs_ordinary_markdown_matches_recount_json_table(self) -> None:
        payload = json.loads(COMMITTED_RECOUNT_JSON.read_text(encoding="utf-8"))
        expected_creators = payload["hit_vs_ordinary"]["anonymized_creators"]
        md_text = COMMITTED_HIT_VS_ORDINARY_MD.read_text(encoding="utf-8")

        row_pattern = re.compile(
            r"^\|\s*(Creator [A-Z])\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|$",
            re.MULTILINE,
        )
        parsed_rows = [
            {
                "label": m.group(1),
                "ordinary_count": int(m.group(2)),
                "same_format_count": int(m.group(3)),
                "hit_length_position": m.group(4),
            }
            for m in row_pattern.finditer(md_text)
        ]
        self.assertEqual(parsed_rows, expected_creators)

        # Verify table notes match recount.json within_creator_differences
        within_diff = payload["hit_vs_ordinary"]["within_creator_differences"]
        cap_note_match = re.search(
            r"(\d+)\s+controls used a different caption style than their paired hit",
            md_text,
        )
        self.assertIsNotNone(cap_note_match)
        assert cap_note_match is not None
        self.assertEqual(
            int(cap_note_match.group(1)),
            within_diff["different_caption_style_controls"],
        )
        overlay_note_match = re.search(
            r"(\d+)\s+controls whose paired hit had none",
            md_text,
        )
        self.assertIsNotNone(overlay_note_match)
        assert overlay_note_match is not None
        self.assertEqual(
            int(overlay_note_match.group(1)),
            within_diff["overlay_controls_where_hit_had_none"],
        )

        # Also verify no small-account handles or ordinary URLs appear in hit_vs_ordinary.md
        md_lower = md_text.lower()
        self.assertNotIn("instagram.com/", md_lower)
        self.assertNotIn("tiktok.com/", md_lower)
        with COMMITTED_VIRAL_CSV.open("r", encoding="utf-8", newline="") as handle:
            small_handles = {
                row["creator_handle"].strip().lower()
                for row in csv.DictReader(handle)
                if int(row["follower_count"]) < 50_000
            }
        for handle in small_handles:
            self.assertNotIn(handle, md_lower)

    def test_readme_marked_blocks_write_and_drift_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            viral_csv = tmp / "viral.csv"
            ord_csv = tmp / "ordinary.csv"
            out_json = tmp / "recount.json"
            out_findings = tmp / "findings.md"
            readme = tmp / "README.md"

            _write_csv(viral_csv, VIRAL_COLUMNS, _synthetic_viral_rows())
            _write_csv(ord_csv, ORDINARY_COLUMNS, _synthetic_ordinary_rows())
            readme.write_text(
                "# Demo\n\n"
                "<!-- BEGIN:RECOUNT_HIT_VS_ORDINARY_TABLE -->\nplaceholder\n"
                "<!-- END:RECOUNT_HIT_VS_ORDINARY_TABLE -->\n\n"
                "<!-- BEGIN:RECOUNT_SUMMARY_STATS -->\nplaceholder\n"
                "<!-- END:RECOUNT_SUMMARY_STATS -->\n",
                encoding="utf-8",
            )

            rc = recount.main(
                [
                    "--viral",
                    str(viral_csv),
                    "--ordinary",
                    str(ord_csv),
                    "--write-json",
                    str(out_json),
                    "--write-findings",
                    str(out_findings),
                    "--write-readme",
                    str(readme),
                ]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(
                recount.check_committed_outputs(
                    viral_csv=viral_csv,
                    recount_json_path=out_json,
                    findings_md_path=out_findings,
                    readme_path=readme,
                ),
                [],
            )

            # Mutate a count in the synthetic README and confirm --check flags drift
            drifted = readme.read_text(encoding="utf-8").replace("Hits (3)", "Hits (99)")
            readme.write_text(drifted, encoding="utf-8")
            errors = recount.check_committed_outputs(
                viral_csv=viral_csv,
                recount_json_path=out_json,
                findings_md_path=out_findings,
                readme_path=readme,
            )
            self.assertTrue(any("marked recount blocks" in err for err in errors))

    def test_check_readme_markdown_require_all_blocks_failures(self) -> None:
        payload = recount.build_recount_payload(
            _synthetic_viral_rows(),
            _synthetic_ordinary_rows(),
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)

            # 1. Missing README.md fails
            missing_errors = recount.check_readme_markdown(
                tmp / "MISSING_README.md",
                payload,
                require_all_blocks=True,
            )
            self.assertTrue(any("Missing README file" in err for err in missing_errors))

            # 2. Missing RECOUNT_SUMMARY_STATS block fails
            only_table = tmp / "README_only_table.md"
            table_md, _ = recount.update_readme_markdown(
                "# Demo\n\n"
                "<!-- BEGIN:RECOUNT_HIT_VS_ORDINARY_TABLE -->\nplaceholder\n"
                "<!-- END:RECOUNT_HIT_VS_ORDINARY_TABLE -->\n",
                payload,
            )
            only_table.write_text(table_md, encoding="utf-8")
            missing_stats_errors = recount.check_readme_markdown(
                only_table,
                payload,
                require_all_blocks=True,
            )
            self.assertTrue(
                any(
                    "missing required marked recount blocks" in err
                    and "RECOUNT_SUMMARY_STATS" in err
                    for err in missing_stats_errors
                )
            )

            # 3. Missing RECOUNT_HIT_VS_ORDINARY_TABLE block fails
            only_stats = tmp / "README_only_stats.md"
            stats_md, _ = recount.update_readme_markdown(
                "# Demo\n\n"
                "<!-- BEGIN:RECOUNT_SUMMARY_STATS -->\nplaceholder\n"
                "<!-- END:RECOUNT_SUMMARY_STATS -->\n",
                payload,
            )
            only_stats.write_text(stats_md, encoding="utf-8")
            missing_table_errors = recount.check_readme_markdown(
                only_stats,
                payload,
                require_all_blocks=True,
            )
            self.assertTrue(
                any(
                    "missing required marked recount blocks" in err
                    and "RECOUNT_HIT_VS_ORDINARY_TABLE" in err
                    for err in missing_table_errors
                )
            )

    def test_ordinary_pair_creator_mismatch_rejected(self) -> None:
        hits = _synthetic_viral_rows()
        bad_ordinary = [
            _make_ordinary_row(
                url="https://example.com/reel/ord_bad",
                creator_handle="wrong_creator",
                paired_viral_url="https://example.com/reel/hit_alpha",
            )
        ]
        with self.assertRaises(ValueError):
            recount.recount_ordinary(hits, bad_ordinary)

    def test_write_json_without_ordinary_preserves_existing_aggregate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            viral_csv = tmp / "viral.csv"
            ord_csv = tmp / "ordinary.csv"
            out_json = tmp / "recount.json"
            out_findings = tmp / "findings.md"

            _write_csv(viral_csv, VIRAL_COLUMNS, _synthetic_viral_rows())
            _write_csv(ord_csv, ORDINARY_COLUMNS, _synthetic_ordinary_rows())
            self.assertEqual(
                recount.main(
                    [
                        "--viral",
                        str(viral_csv),
                        "--ordinary",
                        str(ord_csv),
                        "--write-json",
                        str(out_json),
                        "--write-findings",
                        str(out_findings),
                    ]
                ),
                0,
            )
            before = json.loads(out_json.read_text(encoding="utf-8"))["hit_vs_ordinary"]

            # Re-run --write-json and --write-findings WITHOUT --ordinary
            self.assertEqual(
                recount.main(
                    [
                        "--viral",
                        str(viral_csv),
                        "--write-json",
                        str(out_json),
                        "--write-findings",
                        str(out_findings),
                    ]
                ),
                0,
            )
            after = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(after.get("hit_vs_ordinary"), before)


if __name__ == "__main__":
    unittest.main()
