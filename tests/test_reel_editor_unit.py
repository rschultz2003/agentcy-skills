"""Pure-logic unit tests for reel-editor (Python stdlib only; no ffmpeg/Pillow/Whisper)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "reel-editor" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import _lib  # noqa: E402


class TestSilenceDetectionParser(unittest.TestCase):
    def test_normal_pauses(self) -> None:
        stderr = (
            "[silencedetect @ 0x1] silence_start: 1.25\n"
            "[silencedetect @ 0x1] silence_end: 2.85 | silence_duration: 1.6\n"
            "[silencedetect @ 0x1] silence_start: 5.10\n"
            "[silencedetect @ 0x1] silence_end: 5.45 | silence_duration: 0.35\n"
        )
        self.assertEqual(
            _lib.parse_silencedetect(stderr, duration=8.0),
            [(1.25, 2.85), (5.1, 5.45)],
        )

    def test_unclosed_trailing_silence(self) -> None:
        stderr = (
            "[silencedetect @ 0x1] silence_start: 0.0\n"
            "[silencedetect @ 0x1] silence_end: 0.8 | silence_duration: 0.8\n"
            "[silencedetect @ 0x1] silence_start: 9.2\n"
        )
        self.assertEqual(
            _lib.parse_silencedetect(stderr, duration=10.5),
            [(0.0, 0.8), (9.2, 10.5)],
        )

    def test_empty_output(self) -> None:
        self.assertEqual(_lib.parse_silencedetect("", duration=10.0), [])
        self.assertEqual(_lib.parse_silencedetect("frame=120 fps=30", duration=4.0), [])


class TestKeepSegmentsAndFillers(unittest.TestCase):
    def test_trims_long_pauses_preserves_short_pauses_and_trims_lead_in(self) -> None:
        # 0.0-1.2s leading silence (>= 0.5s), 3.0-3.35s short pause (<= 0.4s -> keep),
        # 5.0-6.5s long pause (> 0.4s -> trim), 8.2-10.0s trailing silence (protect tail 0.35s).
        silences = [(0.0, 1.2), (3.0, 3.35), (5.0, 6.5), (8.2, 10.0)]
        segs = _lib.compute_keep_segments(
            duration=10.0,
            silences=silences,
            max_pause=0.4,
            pad_after=0.12,
            pad_before=0.06,
            pad_last=0.35,
            lead_in_max=0.5,
            fps=30.0,
        )
        self.assertEqual(len(segs), 2)
        # Lead-in before first word at 1.2s stays strictly under 0.5s.
        self.assertGreater(segs[0]["start"], 0.7)
        self.assertLessEqual(1.2 - segs[0]["start"], 0.5)
        # Short pause 3.0-3.35s stayed inside segment 0 without splitting.
        self.assertLess(segs[0]["start"], 3.0)
        self.assertGreater(segs[0]["end"], 5.0)
        # Long pause 5.0-6.5s was cut with word-tail pads (~5.12 and ~6.44).
        self.assertAlmostEqual(segs[0]["end"], 5.133333, places=2)
        self.assertAlmostEqual(segs[1]["start"], 6.433333, places=2)
        # Final word tail protected (~8.2 + 0.35 = 8.55s) and trailing silence trimmed.
        self.assertAlmostEqual(segs[1]["end"], _lib.snap_to_frame(8.55, 30.0), places=5)
        # Frame-grid snapped at 30fps.
        for seg in segs:
            self.assertAlmostEqual(seg["start"] * 30.0, round(seg["start"] * 30.0), places=3)
            self.assertAlmostEqual(seg["end"] * 30.0, round(seg["end"] * 30.0), places=3)

    def test_remove_filler_spans_keeps_normal_words(self) -> None:
        segments = [{"start": 0.0, "end": 6.0}]
        words = [
            {"text": "Summary", "start": 0.2, "end": 0.7},
            {"text": "of", "start": 0.8, "end": 0.95},
            {"text": "um,", "start": 1.2, "end": 1.65},
            {"text": "today", "start": 1.9, "end": 2.3},
            {"text": "uh", "start": 3.0, "end": 3.4},
            {"text": "works.", "start": 3.7, "end": 4.2},
        ]
        cleaned = _lib.remove_filler_spans(segments, words, fps=30.0)
        self.assertEqual(len(cleaned), 3)
        # "Summary" and "of" stay intact in first segment.
        self.assertLessEqual(cleaned[0]["start"], 0.2)
        self.assertGreaterEqual(cleaned[0]["end"], 0.95)
        # "um," span around 1.2-1.65 was excised.
        self.assertGreater(cleaned[1]["start"], 1.55)
        self.assertLessEqual(cleaned[1]["start"], 1.9)
        # "today" stays intact in second segment.
        self.assertGreaterEqual(cleaned[1]["end"], 2.3)
        # "works." stays intact in third segment.
        self.assertLessEqual(cleaned[2]["start"], 3.7)
        self.assertGreaterEqual(cleaned[2]["end"], 4.2)


class TestHookMoveAndTimestampRemap(unittest.TestCase):
    def setUp(self) -> None:
        self.words = [
            {"text": "Welcome", "start": 0.5, "end": 0.9},
            {"text": "back", "start": 1.0, "end": 1.3},
            {"text": "everyone.", "start": 1.4, "end": 1.9},
            {"text": "Here", "start": 4.0, "end": 4.3},
            {"text": "is", "start": 4.35, "end": 4.5},
            {"text": "the", "start": 4.55, "end": 4.7},
            {"text": "real", "start": 4.75, "end": 5.0},
            {"text": "mistake!", "start": 5.05, "end": 5.5},
            {"text": "Let", "start": 6.0, "end": 6.2},
            {"text": "us", "start": 6.25, "end": 6.4},
            {"text": "fix", "start": 6.45, "end": 6.7},
            {"text": "it.", "start": 6.75, "end": 7.0},
        ]
        self.segments = [
            {"start": 0.4, "end": 2.0},
            {"start": 3.9, "end": 7.2},
        ]

    def test_hook_move_noop_when_empty_or_unmatched(self) -> None:
        self.assertEqual(_lib.apply_hook_move(self.segments, self.words, None), self.segments)
        self.assertEqual(_lib.apply_hook_move(self.segments, self.words, "   "), self.segments)
        self.assertEqual(
            _lib.apply_hook_move(self.segments, self.words, "completely unrelated phrase"),
            self.segments,
        )

    def test_hook_move_and_remap(self) -> None:
        moved = _lib.apply_hook_move(
            self.segments,
            self.words,
            "here is the real mistake",
            fps=30.0,
        )
        self.assertTrue(moved[0].get("hook"))
        self.assertGreaterEqual(moved[0]["start"], 3.85)
        self.assertLessEqual(moved[0]["end"], 5.8)

        remapped = _lib.remap_word_timestamps(self.words, moved)
        texts = [w["text"] for w in remapped]
        self.assertEqual(texts[:5], ["Here", "is", "the", "real", "mistake!"])
        self.assertEqual(texts[5:8], ["Welcome", "back", "everyone."])
        self.assertEqual(texts[8:], ["Let", "us", "fix", "it."])

        # Hook words now sit near t=0 and timestamps are strictly monotonic in output order.
        self.assertLess(remapped[0]["start"], 0.25)
        for prev, nxt in zip(remapped, remapped[1:]):
            self.assertLessEqual(prev["start"], nxt["start"])

    def test_remap_across_multiple_cuts(self) -> None:
        remapped = _lib.remap_word_timestamps(self.words, self.segments)
        # Segment 0 is [0.4, 2.0] (dur 1.6s); Segment 1 is [3.9, 7.2].
        # "Welcome" at 0.5 -> 0.1s; "Here" at 4.0 -> 1.6 + (4.0 - 3.9) = 1.7s.
        welcome = next(w for w in remapped if w["text"] == "Welcome")
        here = next(w for w in remapped if w["text"] == "Here")
        self.assertAlmostEqual(welcome["start"], 0.1, places=3)
        self.assertAlmostEqual(here["start"], 1.7, places=3)


class TestCaptionChunking(unittest.TestCase):
    def setUp(self) -> None:
        self.words = [
            {"text": "One", "start": 0.1, "end": 0.35},
            {"text": "two", "start": 0.4, "end": 0.65},
            {"text": "three", "start": 0.7, "end": 0.95},
            {"text": "four", "start": 1.0, "end": 1.25},
            {"text": "five", "start": 1.3, "end": 1.55},
        ]

    def test_plain_chunks(self) -> None:
        cues = _lib.chunk_captions(self.words, words_per_chunk=3, style="plain")
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0]["text"], "One two three")
        self.assertIsNone(cues[0]["active_index"])
        self.assertAlmostEqual(cues[0]["start"], 0.1)
        self.assertAlmostEqual(cues[0]["end"], 0.95)
        self.assertEqual(cues[1]["text"], "four five")

    def test_highlight_cues(self) -> None:
        cues = _lib.chunk_captions(self.words, words_per_chunk=3, style="highlight")
        self.assertEqual(len(cues), 5)
        self.assertEqual([c["active_index"] for c in cues], [0, 1, 2, 0, 1])
        self.assertEqual(cues[0]["text"], "One two three")
        self.assertEqual(cues[3]["text"], "four five")
        for prev, nxt in zip(cues, cues[1:]):
            self.assertLessEqual(prev["end"], nxt["start"])


class TestEdlSafetyAndScorecard(unittest.TestCase):
    def test_build_edl_realistic_shape_and_duration_warning(self) -> None:
        inspect_meta = {
            "duration": 18.0,
            "width": 1920,
            "height": 1080,
            "fps": 30.0,
            "orientation": "horizontal",
            "rotation": 0,
            "has_audio": True,
        }
        words = [
            {"text": "Most", "start": 1.0, "end": 1.3},
            {"text": "people", "start": 1.35, "end": 1.7},
            {"text": "miss", "start": 1.75, "end": 2.0},
            {"text": "this", "start": 2.05, "end": 2.3},
            {"text": "step.", "start": 2.35, "end": 2.7},
            {"text": "Keep", "start": 5.2, "end": 5.5},
            {"text": "pauses", "start": 5.55, "end": 5.9},
            {"text": "tight.", "start": 5.95, "end": 6.3},
        ]
        silences = [(0.0, 1.0), (2.75, 5.15), (6.4, 18.0)]
        edl = _lib.build_edl(
            source_path="/tmp/raw.mp4",
            inspect_meta=inspect_meta,
            words=words,
            silences=silences,
            title_text="Stop leaving dead air",
            caption_style="plain",
        )
        self.assertEqual(edl["version"], 1)
        self.assertEqual(len(edl["segments"]), 2)
        self.assertTrue(edl["title"]["enabled"])
        self.assertEqual(edl["title"]["text"], "Stop leaving dead air")
        self.assertTrue(edl["captions"]["enabled"])
        self.assertGreater(len(edl["captions"]["cues"]), 0)
        # Under 45s emits a warning without dropping segments.
        self.assertTrue(any("45 to 90s" in w for w in edl["warnings"]))
        self.assertGreater(edl["stats"]["time_removed"], 10.0)

    def test_validate_output_not_source(self) -> None:
        with self.assertRaises(ValueError):
            _lib.validate_output_not_source("/tmp/sample.mp4", "/tmp/./sample.mp4")
        _lib.validate_output_not_source("/tmp/sample.mp4", "/tmp/sample_edit.mp4")

    def test_format_scorecard_counts_and_verbatim_footer(self) -> None:
        text = _lib.format_scorecard(
            {
                "video": "/tmp/final.mp4",
                "width": 1080,
                "height": 1920,
                "is_vertical_9_16": True,
                "has_audio": True,
                "duration": 62.4,
                "title_status": "PRESENT (verified on frame 1)",
                "captions_status": "PRESENT (verified 3/3 cues, 2/2 gaps clear)",
                "caption_style": "plain",
                "overlays_status": "ABSENT (none supplied)",
                "silence_share_pct": 4.2,
                "silence_seconds": 2.6,
                "longest_pause_s": 0.36,
                "pauses_over_0_4s": 0,
                "source_silence_share_pct": 22.0,
                "source_silence_seconds": 17.5,
                "font_used": "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            }
        )
        self.assertIn("69 of 81", text)
        self.assertIn("25 of 25 small accounts", text)
        self.assertIn("64 of 81", text)
        self.assertIn("57 of 81", text)
        self.assertEqual(
            text.splitlines()[-1],
            "This checks the baseline edit that viral small-account videos share. "
            "It does not predict views.",
        )

    def test_all_11_scripts_support_help_without_media_deps(self) -> None:
        expected_scripts = (
            "setup.py",
            "inspect_clip.py",
            "transcribe.py",
            "plan_edit.py",
            "cut.py",
            "reframe.py",
            "title.py",
            "captions.py",
            "overlays.py",
            "render.py",
            "score.py",
        )
        for name in expected_scripts:
            script = SCRIPTS_DIR / name
            with self.subTest(script=name):
                self.assertTrue(script.is_file(), f"Missing script {script}")
                proc = subprocess.run(
                    [sys.executable, str(script), "--help"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"{name} --help failed: {proc.stderr}")

    def test_validate_output_not_source_blocks_hard_links_and_symlinks(self) -> None:
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "source.mp4"
            src.write_bytes(b"fake")
            hardlink = tmp_dir / "hardlink.mp4"
            os.link(src, hardlink)
            symlink = tmp_dir / "symlink.mp4"
            os.symlink(src, symlink)

            with self.assertRaises(ValueError):
                _lib.validate_output_not_source(src, hardlink)
            with self.assertRaises(ValueError):
                _lib.validate_output_not_source(src, symlink)

    def test_build_caption_timeline_zero_cumulative_drift_across_short_gaps(self) -> None:
        # 100 cues separated by 8ms gaps (<10ms min_gap): total elapsed time must not drift.
        cues = []
        t = 0.0
        for idx in range(100):
            start = round(t, 6)
            end = round(t + 0.5, 6)
            cues.append({"start": start, "end": end, "text": f"word {idx}"})
            t = end + 0.008
        output_duration = cues[-1]["end"]
        entries, _gaps = _lib.build_caption_timeline(cues, output_duration)
        total_elapsed = sum(float(e["duration"]) for e in entries)
        self.assertAlmostEqual(total_elapsed, output_duration, places=5)
        self.assertAlmostEqual(entries[-1]["end"], output_duration, places=5)

    def test_compute_edl_hash_changes_when_edl_changes(self) -> None:
        edl_a = {"title": {"text": "First"}, "segments": [{"start": 0.0, "end": 5.0}]}
        edl_b = {"title": {"text": "Second"}, "segments": [{"start": 0.0, "end": 5.0}]}
        self.assertNotEqual(_lib.compute_edl_hash(edl_a), _lib.compute_edl_hash(edl_b))
        self.assertEqual(_lib.compute_edl_hash(edl_a), _lib.compute_edl_hash(dict(edl_a)))

    def test_plan_edit_refuses_to_overwrite_overlay_asset(self) -> None:
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            video = tmp_dir / "raw.mp4"
            video.write_bytes(b"fake-video")
            overlay = tmp_dir / "ov.png"
            original_bytes = b"\x89PNG\r\n\x1a\nfake-overlay"
            overlay.write_bytes(original_bytes)
            inspect_json = tmp_dir / "inspect.json"
            inspect_json.write_text(
                json.dumps(
                    {
                        "duration": 5.0,
                        "width": 1920,
                        "height": 1080,
                        "fps": 30.0,
                        "orientation": "horizontal",
                        "rotation": 0,
                        "has_audio": True,
                    }
                ),
                encoding="utf-8",
            )
            transcript_json = tmp_dir / "transcript.json"
            transcript_json.write_text(
                json.dumps({"language": "en", "duration": 5.0, "words": []}),
                encoding="utf-8",
            )
            silences_json = tmp_dir / "silences.json"
            silences_json.write_text(json.dumps({"silences": []}), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "plan_edit.py"),
                    "--video",
                    str(video),
                    "--transcript",
                    str(transcript_json),
                    "--inspect",
                    str(inspect_json),
                    "--silences-json",
                    str(silences_json),
                    "--overlays",
                    f"{overlay}@0:1",
                    "--out",
                    str(overlay),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("ERROR:", proc.stderr)
            self.assertIn("Refusing to overwrite input file", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(overlay.read_bytes(), original_bytes)


if __name__ == "__main__":
    unittest.main()
