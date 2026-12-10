"""Integration tests for hook-writer -> reel-editor JSON handoff (pure stdlib).

Runs inside the required Check job without ffmpeg, Pillow, or Whisper.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_EXAMPLES_DIR = REPO_ROOT / "skills" / "hook-writer" / "examples"
CHECK_HOOKS_SCRIPT = REPO_ROOT / "skills" / "hook-writer" / "scripts" / "check_hooks.py"
PLAN_EDIT_SCRIPT = REPO_ROOT / "skills" / "reel-editor" / "scripts" / "plan_edit.py"

_JSON_BLOCK_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)
_TOKEN_RE = re.compile(r"[a-z0-9']+")


def _extract_handoff_json(markdown_path: Path) -> dict[str, object]:
    text = markdown_path.read_text(encoding="utf-8")
    matches = _JSON_BLOCK_RE.findall(text)
    if not matches:
        raise AssertionError(f"No fenced JSON handoff block found in {markdown_path}")
    payload = json.loads(matches[-1])
    if not isinstance(payload, dict):
        raise AssertionError(f"Handoff JSON in {markdown_path} is not an object")
    return payload


def _build_synthetic_transcript(
    hook_line: str,
    include_hook: bool,
) -> tuple[dict, list[list[float]]]:
    """Create a deterministic word-level transcript and silence list for plan_edit.py."""
    intro = "Welcome back everyone, today we walk through the exact setup."
    closing = "That is the full fix and it holds up every week."

    sections: list[tuple[float, str]] = [(1.0, intro)]
    if include_hook:
        sections.append((6.0, hook_line))
        sections.append((11.5, closing))
        silences = [[0.0, 1.0], [4.3, 6.0], [9.8, 11.5], [14.8, 16.0]]
        total_duration = 16.0
    else:
        sections.append((6.0, closing))
        silences = [[0.0, 1.0], [4.3, 6.0], [9.3, 11.0]]
        total_duration = 11.0

    words: list[dict[str, object]] = []
    for start_t, sentence in sections:
        tokens = sentence.split()
        cursor = start_t
        for tok in tokens:
            words.append(
                {
                    "text": tok,
                    "start": round(cursor, 3),
                    "end": round(cursor + 0.24, 3),
                }
            )
            cursor += 0.28

    return (
        {
            "language": "en",
            "duration": total_duration,
            "words": words,
        },
        silences,
    )


class TestHookWriterToReelEditorHandoff(unittest.TestCase):
    def test_example_handoffs_validate_and_feed_plan_edit(self) -> None:
        example_files = sorted(HOOK_EXAMPLES_DIR.glob("*.md"))
        required_examples = {
            "01-software-engineering.md",
            "02-personal-finance.md",
            "03-home-cooking.md",
        }
        discovered_names = {path.name for path in example_files}
        missing = sorted(required_examples - discovered_names)
        self.assertEqual(
            missing,
            [],
            f"Missing required hook-writer examples in {HOOK_EXAMPLES_DIR}: {missing}",
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            dummy_video = tmp_dir / "source.mp4"
            dummy_video.write_bytes(b"synthetic-placeholder")

            for idx, example_path in enumerate(example_files, start=1):
                with self.subTest(example=example_path.name):
                    handoff = _extract_handoff_json(example_path)
                    # Confirm extra handoff metadata fields are present in every example.
                    self.assertIn("hook_type", handoff)
                    self.assertIn("ending_note", handoff)
                    self.assertIsInstance(handoff["hook_line"], str)
                    self.assertIsInstance(handoff["title_text"], str)

                    handoff_path = tmp_dir / f"hook_{idx}.json"
                    handoff_path.write_text(json.dumps(handoff, indent=2), encoding="utf-8")

                    # 1. Verify handoff JSON passes check_hooks.py --handoff.
                    check_proc = subprocess.run(
                        [sys.executable, str(CHECK_HOOKS_SCRIPT), "--handoff", str(handoff_path)],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        check_proc.returncode,
                        0,
                        f"check_hooks.py --handoff failed for {example_path.name}: "
                        f"{check_proc.stdout}\n{check_proc.stderr}",
                    )
                    self.assertIn("OK:", check_proc.stdout)

                    # 2. Feed handoff JSON into plan_edit.py when hook_line exists in transcript.
                    transcript, silences = _build_synthetic_transcript(
                        str(handoff["hook_line"]),
                        include_hook=True,
                    )
                    inspect_path = tmp_dir / f"inspect_{idx}.json"
                    inspect_path.write_text(
                        json.dumps(
                            {
                                "duration": transcript["duration"],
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
                    transcript_path = tmp_dir / f"transcript_{idx}.json"
                    transcript_path.write_text(json.dumps(transcript), encoding="utf-8")
                    silences_path = tmp_dir / f"silences_{idx}.json"
                    silences_path.write_text(json.dumps({"silences": silences}), encoding="utf-8")
                    edl_path = tmp_dir / f"edl_{idx}.json"

                    plan_proc = subprocess.run(
                        [
                            sys.executable,
                            str(PLAN_EDIT_SCRIPT),
                            "--video",
                            str(dummy_video),
                            "--transcript",
                            str(transcript_path),
                            "--inspect",
                            str(inspect_path),
                            "--silences-json",
                            str(silences_path),
                            "--hook-json",
                            str(handoff_path),
                            "--out",
                            str(edl_path),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        plan_proc.returncode,
                        0,
                        f"plan_edit.py failed for {example_path.name}: "
                        f"{plan_proc.stdout}\n{plan_proc.stderr}",
                    )
                    edl = json.loads(edl_path.read_text(encoding="utf-8"))
                    self.assertTrue(edl["title"]["enabled"])
                    self.assertEqual(edl["title"]["text"], handoff["title_text"])
                    self.assertTrue(edl["hook_move"]["enabled"])
                    self.assertTrue(
                        edl["hook_move"]["applied"],
                        f"Expected hook_move applied for {example_path.name}; "
                        f"edl={edl['hook_move']}",
                    )
                    self.assertTrue(edl["segments"][0].get("hook"))

                    expected_tokens = _TOKEN_RE.findall(str(handoff["hook_line"]).lower())
                    remapped_tokens = _TOKEN_RE.findall(
                        " ".join(str(w["text"]) for w in edl["remapped_words"]).lower()
                    )
                    self.assertEqual(remapped_tokens[: len(expected_tokens)], expected_tokens)

    def test_handoff_gracefully_skips_hook_move_when_line_absent_from_transcript(self) -> None:
        handoff = _extract_handoff_json(HOOK_EXAMPLES_DIR / "03-home-cooking.md")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            dummy_video = tmp_dir / "source.mp4"
            dummy_video.write_bytes(b"synthetic-placeholder")
            handoff_path = tmp_dir / "hook.json"
            handoff_path.write_text(json.dumps(handoff, indent=2), encoding="utf-8")

            transcript, silences = _build_synthetic_transcript(
                str(handoff["hook_line"]),
                include_hook=False,
            )
            inspect_path = tmp_dir / "inspect.json"
            inspect_path.write_text(
                json.dumps(
                    {
                        "duration": transcript["duration"],
                        "width": 1080,
                        "height": 1920,
                        "fps": 30.0,
                        "orientation": "vertical",
                        "rotation": 0,
                        "has_audio": True,
                    }
                ),
                encoding="utf-8",
            )
            transcript_path = tmp_dir / "transcript.json"
            transcript_path.write_text(json.dumps(transcript), encoding="utf-8")
            silences_path = tmp_dir / "silences.json"
            silences_path.write_text(json.dumps({"silences": silences}), encoding="utf-8")
            edl_path = tmp_dir / "edl.json"

            plan_proc = subprocess.run(
                [
                    sys.executable,
                    str(PLAN_EDIT_SCRIPT),
                    "--video",
                    str(dummy_video),
                    "--transcript",
                    str(transcript_path),
                    "--inspect",
                    str(inspect_path),
                    "--silences-json",
                    str(silences_path),
                    "--hook-json",
                    str(handoff_path),
                    "--out",
                    str(edl_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(plan_proc.returncode, 0, plan_proc.stderr)
            edl = json.loads(edl_path.read_text(encoding="utf-8"))
            self.assertEqual(edl["title"]["text"], handoff["title_text"])
            self.assertTrue(edl["hook_move"]["enabled"])
            self.assertFalse(edl["hook_move"]["applied"])
            self.assertTrue(any("not moved" in w for w in edl["warnings"]))


if __name__ == "__main__":
    unittest.main()
