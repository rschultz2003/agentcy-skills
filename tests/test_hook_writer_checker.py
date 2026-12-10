"""Unit tests for skills/hook-writer/scripts/check_hooks.py."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECKER_PATH = REPO_ROOT / "skills" / "hook-writer" / "scripts" / "check_hooks.py"
EXAMPLES_DIR = REPO_ROOT / "skills" / "hook-writer" / "examples"


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_hooks", CHECKER_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestHookWriterChecker(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.checker = _load_checker()

    def test_committed_examples_pass_checker(self) -> None:
        example_files = sorted(EXAMPLES_DIR.glob("*.md"))
        self.assertGreaterEqual(len(example_files), 3)
        for path in example_files:
            with self.subTest(example=path.name):
                errors = self.checker.validate_markdown_output(path.read_text(encoding="utf-8"))
                self.assertEqual(errors, [], f"{path.name} failed: {errors}")

    def test_rejects_mismatched_heading_type_count(self) -> None:
        sample = (EXAMPLES_DIR / "01-software-engineering.md").read_text(encoding="utf-8")
        broken = sample.replace("across 5 hook types", "across 4 hook types")
        errors = self.checker.validate_markdown_output(broken)
        self.assertTrue(any("heading claims 4" in err for err in errors))

    def test_rejects_over_12_word_hook(self) -> None:
        errors = self.checker.validate_handoff_dict(
            {
                "hook_line": (
                    "one two three four five six seven eight nine ten eleven twelve thirteen"
                ),
                "title_text": "Short title",
                "hook_type": "question",
                "ending_note": "Payoff line.",
            }
        )
        self.assertTrue(any("13 words" in err for err in errors))

    def test_rejects_invalid_hook_type(self) -> None:
        errors = self.checker.validate_handoff_dict(
            {
                "hook_line": "Why does this query scan every row?",
                "title_text": "Why this query scans",
                "hook_type": "clickbait",
                "ending_note": "Payoff line.",
            }
        )
        self.assertTrue(any("not one of" in err for err in errors))


if __name__ == "__main__":
    unittest.main()
