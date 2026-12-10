"""Repository hygiene and skill contract validators (pure Python stdlib)."""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parent.parent

EM_DASH = "\u2014"

FORBIDDEN_FILENAMES = frozenset(
    {
        "ordinary_videos.csv",
        "tiktok_controls.csv",
    }
)

FORBIDDEN_MEDIA_EXTENSIONS = frozenset(
    {
        ".mp4",
        ".mov",
        ".mkv",
        ".webm",
        ".avi",
        ".wav",
        ".mp3",
        ".m4a",
        ".aac",
        ".flac",
    }
)

BANNED_CLAIM_PHRASES = (
    "proven to go viral",
    "the viral formula",
    "trained on viral videos",
    "guaranteed",
)

BANNED_CLAIM_PATTERNS = tuple(
    (
        phrase,
        re.compile(
            r"\b" + r"\s+".join(re.escape(word) for word in phrase.split()) + r"\b",
            re.IGNORECASE,
        ),
    )
    for phrase in BANNED_CLAIM_PHRASES
)

BANNED_CLAIMS_ALLOWLIST = frozenset(
    {
        "SPEC.md",
        "CONTRIBUTING.md",
        "tests/test_repo_hygiene.py",
    }
)

VENDOR_MODEL_PATTERN = re.compile(
    r"\b(?:"
    r"claude|anthropic|openai|chatgpt|codex|cursor|grok|gemini|"
    r"gpt-\d\w*|sonnet|opus|haiku|elevenlabs|higgsfield"
    r")\b",
    re.IGNORECASE,
)

SKILL_ALLOWED_KEYS = frozenset({"name", "description"})
SKILL_MAX_LINES = 200

_FRONTMATTER_KEY_RE = re.compile(r"^([A-Za-z0-9_-]+)\s*:(.*)$")
_BLOCK_SCALAR_RE = re.compile(r"^([>|])([+-]?\d*|\d*[+-]?)(?:\s+#.*)?$")
_PLAIN_SCALAR_COLON_RE = re.compile(r":(?:\s|$)")
_SENTENCE_BREAK_RE = re.compile(
    r"""(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)[.!?]+["')\]]*\s+\S""",
    re.IGNORECASE,
)


def git_tracked_files(repo_root: Path = REPO_ROOT) -> list[str]:
    """Return tracked POSIX-relative file paths from git ls-files."""
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=repo_root,
        capture_output=True,
        check=True,
    )
    raw_entries = result.stdout.split(b"\x00")
    return [entry.decode("utf-8") for entry in raw_entries if entry]


def read_utf8_text(path: Path) -> str | None:
    """Return UTF-8 text content of path, or None for missing or binary files."""
    if not path.is_file():
        return None
    data = path.read_bytes()
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _parse_double_quoted_scalar(raw: str) -> str:
    """Parse a single-line YAML double-quoted scalar."""
    chars: list[str] = []
    idx = 1
    length = len(raw)
    escaped = False
    while idx < length:
        ch = raw[idx]
        if escaped:
            escape_map = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
            chars.append(escape_map.get(ch, ch))
            escaped = False
            idx += 1
            continue
        if ch == "\\":
            escaped = True
            idx += 1
            continue
        if ch == '"':
            trailing = raw[idx + 1 :].strip()
            if trailing and not trailing.startswith("#"):
                raise ValueError(f"Unexpected trailing characters after quoted value: {raw!r}")
            return "".join(chars)
        chars.append(ch)
        idx += 1
    raise ValueError(f"Unclosed double-quoted scalar in frontmatter: {raw!r}")


def _parse_single_quoted_scalar(raw: str) -> str:
    """Parse a single-line YAML single-quoted scalar."""
    chars: list[str] = []
    idx = 1
    length = len(raw)
    while idx < length:
        ch = raw[idx]
        if ch == "'":
            if idx + 1 < length and raw[idx + 1] == "'":
                chars.append("'")
                idx += 2
                continue
            trailing = raw[idx + 1 :].strip()
            if trailing and not trailing.startswith("#"):
                raise ValueError(f"Unexpected trailing characters after quoted value: {raw!r}")
            return "".join(chars)
        chars.append(ch)
        idx += 1
    raise ValueError(f"Unclosed single-quoted scalar in frontmatter: {raw!r}")


def _strip_plain_inline_comment(value: str) -> str:
    """Strip a YAML inline comment preceded by whitespace from a plain scalar."""
    match = re.search(r"\s+#", value)
    if match:
        return value[: match.start()].rstrip()
    return value.rstrip()


def parse_skill_frontmatter(content: str) -> dict[str, str]:
    """Parse flat string YAML frontmatter delimited by '---' lines using stdlib only."""
    lines = content.splitlines()
    if not lines or lines[0].rstrip() != "---":
        raise ValueError("SKILL.md must begin with a '---' YAML frontmatter delimiter on line 1")

    closing_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].rstrip() == "---":
            closing_idx = idx
            break
    if closing_idx is None:
        raise ValueError("SKILL.md YAML frontmatter is missing a closing '---' delimiter")

    fm_lines = lines[1:closing_idx]
    result: dict[str, str] = {}
    idx = 0
    total = len(fm_lines)

    while idx < total:
        line = fm_lines[idx]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue

        if line[0].isspace():
            raise ValueError(f"Unexpected indentation in frontmatter: {line!r}")

        if stripped == "-" or stripped.startswith("- "):
            raise ValueError(f"Top-level sequence is not allowed in frontmatter: {line!r}")

        match = _FRONTMATTER_KEY_RE.match(line)
        if not match:
            raise ValueError(f"Malformed frontmatter line: {line!r}")

        key = match.group(1)
        raw_val = match.group(2).strip()
        if key in result:
            raise ValueError(f"Duplicate frontmatter key: {key!r}")

        idx += 1

        block_match = _BLOCK_SCALAR_RE.match(raw_val)
        if block_match:
            style = block_match.group(1)
            collected: list[str] = []
            base_indent: int | None = None
            while idx < total:
                next_line = fm_lines[idx]
                if not next_line.strip():
                    collected.append("")
                    idx += 1
                    continue
                indent = len(next_line) - len(next_line.lstrip(" "))
                if indent == 0:
                    break
                if "\t" in next_line[:indent]:
                    raise ValueError(f"Tabs are not allowed for YAML indentation: {next_line!r}")
                if base_indent is None:
                    base_indent = indent
                if indent < base_indent:
                    raise ValueError(f"Inconsistent indentation in block scalar for {key!r}")
                collected.append(next_line[base_indent:])
                idx += 1

            while collected and collected[-1] == "":
                collected.pop()

            if style == ">":
                paragraphs: list[str] = []
                current: list[str] = []
                for item in collected:
                    if item == "":
                        if current:
                            paragraphs.append(" ".join(part.strip() for part in current))
                            current = []
                    else:
                        current.append(item)
                if current:
                    paragraphs.append(" ".join(part.strip() for part in current))
                result[key] = "\n\n".join(paragraphs)
            else:
                result[key] = "\n".join(collected)
            continue

        if raw_val == "":
            peek = idx
            while peek < total and not fm_lines[peek].strip():
                peek += 1
            if peek < total and fm_lines[peek][0].isspace():
                raise ValueError(
                    f"Frontmatter key {key!r} must be a scalar string, not a nested structure"
                )
            result[key] = ""
            continue

        if raw_val.startswith("[") or raw_val.startswith("{"):
            raise ValueError(f"Frontmatter key {key!r} must be a scalar string, not a collection")

        if raw_val.startswith('"'):
            result[key] = _parse_double_quoted_scalar(raw_val)
            continue

        if raw_val.startswith("'"):
            result[key] = _parse_single_quoted_scalar(raw_val)
            continue

        plain_parts = [_strip_plain_inline_comment(raw_val)]
        while idx < total:
            next_line = fm_lines[idx]
            if not next_line.strip():
                peek = idx + 1
                while peek < total and not fm_lines[peek].strip():
                    peek += 1
                if peek < total and next_line == "" and fm_lines[peek][0].isspace():
                    plain_parts.append("")
                    idx += 1
                    continue
                break
            if next_line[0].isspace():
                if next_line.lstrip().startswith("- "):
                    raise ValueError(f"Nested sequence not allowed in scalar for {key!r}")
                plain_parts.append(_strip_plain_inline_comment(next_line.strip()))
                idx += 1
            else:
                break

        joined = " ".join(part for part in plain_parts if part != "")
        if "" in plain_parts:
            paragraphs = []
            current = []
            for part in plain_parts:
                if part == "":
                    if current:
                        paragraphs.append(" ".join(current))
                        current = []
                else:
                    current.append(part)
            if current:
                paragraphs.append(" ".join(current))
            joined = "\n\n".join(paragraphs)

        if _PLAIN_SCALAR_COLON_RE.search(joined):
            raise ValueError(
                f"Unquoted ': ' in plain scalar for key {key!r}; quote the value if intended"
            )
        result[key] = joined

    return result


def is_single_sentence(description: str) -> bool:
    """Return True if description is non-empty and consists of a single sentence."""
    stripped = description.strip()
    if not stripped:
        return False
    if not re.search(r"[A-Za-z0-9]", stripped):
        return False
    if re.search(r"\n\s*\n", stripped):
        return False
    normalized = " ".join(stripped.split())
    body = re.sub(r"[.!?]+$", "", normalized).strip()
    if not body:
        return False
    return _SENTENCE_BREAK_RE.search(body) is None


def validate_skill_markdown(content: str, expected_name: str) -> list[str]:
    """Validate SKILL.md content against the cross-agent skill contract."""
    errors: list[str] = []
    line_count = len(content.splitlines())
    if line_count > SKILL_MAX_LINES:
        errors.append(f"line count {line_count} exceeds maximum of {SKILL_MAX_LINES}")

    try:
        frontmatter = parse_skill_frontmatter(content)
    except ValueError as exc:
        errors.append(str(exc))
        return errors

    keys = set(frontmatter.keys())
    missing = sorted(SKILL_ALLOWED_KEYS - keys)
    extra = sorted(keys - SKILL_ALLOWED_KEYS)
    if missing:
        errors.append(f"missing required frontmatter keys: {', '.join(missing)}")
    if extra:
        errors.append(f"disallowed extra frontmatter keys: {', '.join(extra)}")

    if "name" in frontmatter:
        actual_name = frontmatter["name"]
        if not actual_name:
            errors.append("frontmatter 'name' must be non-empty")
        elif actual_name != expected_name:
            errors.append(
                f"frontmatter 'name' ({actual_name!r}) does not match "
                f"parent directory name ({expected_name!r})"
            )

    if "description" in frontmatter:
        description = frontmatter["description"]
        if not description.strip():
            errors.append("frontmatter 'description' must be non-empty")
        elif not is_single_sentence(description):
            errors.append(
                f"frontmatter 'description' must be a single sentence: {description!r}"
            )

    return errors


def find_vendor_model_matches(text: str) -> list[str]:
    """Return all vendor or model name matches found in text."""
    return [match.group(0) for match in VENDOR_MODEL_PATTERN.finditer(text)]


class TestRepoHygiene(unittest.TestCase):
    """Repository-wide hygiene checks."""

    def test_gitignore_env_rules(self) -> None:
        gitignore_path = REPO_ROOT / ".gitignore"
        self.assertTrue(gitignore_path.is_file(), ".gitignore must exist at repository root")
        lines = [line.strip() for line in gitignore_path.read_text(encoding="utf-8").splitlines()]
        self.assertIn(".env*", lines, ".gitignore must contain '.env*'")
        self.assertIn("!.env.example", lines, ".gitignore must contain '!.env.example'")
        self.assertLess(
            lines.index(".env*"),
            lines.index("!.env.example"),
            "!.env.example must appear after .env* in .gitignore",
        )

    def test_no_forbidden_files_or_media_tracked(self) -> None:
        violations: list[str] = []
        for rel_path in git_tracked_files():
            posix = PurePosixPath(rel_path)
            if posix.name.lower() in FORBIDDEN_FILENAMES:
                violations.append(f"forbidden filename: {rel_path}")
            if posix.suffix.lower() in FORBIDDEN_MEDIA_EXTENSIONS:
                violations.append(f"forbidden media extension: {rel_path}")
        self.assertEqual(
            violations,
            [],
            "Forbidden files tracked in git:\n" + "\n".join(violations),
        )

    def test_no_em_dashes_in_tracked_files(self) -> None:
        violations: list[str] = []
        for rel_path in git_tracked_files():
            text = read_utf8_text(REPO_ROOT / rel_path)
            if text is None:
                continue
            for line_no, line in enumerate(text.splitlines(), start=1):
                if EM_DASH in line:
                    violations.append(f"{rel_path}:{line_no}")
        self.assertEqual(
            violations,
            [],
            "Unicode em dash (U+2014) found in tracked files:\n" + "\n".join(violations),
        )

    def test_no_em_dashes_in_recent_commit_messages(self) -> None:
        result = subprocess.run(
            ["git", "log", "-n", "20", "--format=%B"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertNotIn(
            EM_DASH,
            result.stdout,
            "Unicode em dash (U+2014) found in recent commit messages",
        )

    def test_no_banned_claim_phrases_in_tracked_files(self) -> None:
        violations: list[str] = []
        for rel_path in git_tracked_files():
            if rel_path in BANNED_CLAIMS_ALLOWLIST:
                continue
            text = read_utf8_text(REPO_ROOT / rel_path)
            if text is None:
                continue
            for phrase, pattern in BANNED_CLAIM_PATTERNS:
                if pattern.search(text):
                    violations.append(f"{rel_path}: matched banned phrase {phrase!r}")
        self.assertEqual(
            violations,
            [],
            "Banned claim phrases found outside allowlist:\n" + "\n".join(violations),
        )

    def test_skill_markdown_contracts(self) -> None:
        skills_dir = REPO_ROOT / "skills"
        if not skills_dir.is_dir():
            return

        skill_files = sorted(skills_dir.glob("*/SKILL.md"))
        violations: list[str] = []
        for skill_md in skill_files:
            expected_name = skill_md.parent.name
            content = skill_md.read_text(encoding="utf-8")
            errors = validate_skill_markdown(content, expected_name)
            for error in errors:
                rel = skill_md.relative_to(REPO_ROOT).as_posix()
                violations.append(f"{rel}: {error}")

        self.assertEqual(
            violations,
            [],
            "SKILL.md contract violations:\n" + "\n".join(violations),
        )

    def test_no_vendor_or_model_names_in_skills(self) -> None:
        skills_dir = REPO_ROOT / "skills"
        if not skills_dir.is_dir():
            return

        violations: list[str] = []
        for path in sorted(skills_dir.rglob("*")):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            text = read_utf8_text(path)
            if text is None:
                continue
            for line_no, line in enumerate(text.splitlines(), start=1):
                matches = find_vendor_model_matches(line)
                if matches:
                    rel = path.relative_to(REPO_ROOT).as_posix()
                    violations.append(f"{rel}:{line_no}: {', '.join(matches)}")

        self.assertEqual(
            violations,
            [],
            "Vendor or model names found under skills/:\n" + "\n".join(violations),
        )


class TestSkillFrontmatterParser(unittest.TestCase):
    """Unit tests for the pure-stdlib SKILL.md frontmatter parser and validators."""

    def test_valid_minimal_skill(self) -> None:
        content = (
            "---\n"
            "name: hook-writer\n"
            "description: Find, write, and score short-form video openings.\n"
            "---\n\n"
            "# Hook Writer\n"
        )
        self.assertEqual(validate_skill_markdown(content, "hook-writer"), [])

    def test_valid_quoted_and_folded_description(self) -> None:
        quoted = (
            "---\n"
            'name: "reel-editor"\n'
            'description: "Turns raw talking footage into a 9:16 video (e.g. talking head)."\n'
            "---\n"
            "Body\n"
        )
        self.assertEqual(validate_skill_markdown(quoted, "reel-editor"), [])

        folded = (
            "---\n"
            "name: 'reel-editor'\n"
            "description: >\n"
            "  Turns raw talking footage into a 9:16 vertical video\n"
            "  using Python 3.11 and a baseline edit scorecard.\n"
            "---\n"
            "Body\n"
        )
        self.assertEqual(validate_skill_markdown(folded, "reel-editor"), [])

    def test_missing_opening_delimiter(self) -> None:
        content = "name: hook-writer\ndescription: Single sentence.\n---\n"
        errors = validate_skill_markdown(content, "hook-writer")
        self.assertTrue(errors)
        self.assertIn("line 1", errors[0])

    def test_missing_closing_delimiter(self) -> None:
        content = "---\nname: hook-writer\ndescription: Single sentence.\n"
        errors = validate_skill_markdown(content, "hook-writer")
        self.assertTrue(errors)
        self.assertIn("closing", errors[0])

    def test_extra_frontmatter_key_rejected(self) -> None:
        content = (
            "---\n"
            "name: hook-writer\n"
            "description: Single sentence.\n"
            "version: 1.0\n"
            "---\n"
        )
        errors = validate_skill_markdown(content, "hook-writer")
        self.assertTrue(any("extra frontmatter keys" in err for err in errors))

    def test_missing_required_key_rejected(self) -> None:
        content = "---\nname: hook-writer\n---\n"
        errors = validate_skill_markdown(content, "hook-writer")
        self.assertTrue(any("missing required frontmatter keys" in err for err in errors))

    def test_duplicate_key_rejected(self) -> None:
        content = (
            "---\n"
            "name: hook-writer\n"
            "name: hook-writer\n"
            "description: Single sentence.\n"
            "---\n"
        )
        errors = validate_skill_markdown(content, "hook-writer")
        self.assertTrue(any("Duplicate" in err for err in errors))

    def test_mismatched_parent_dir_name_rejected(self) -> None:
        content = (
            "---\n"
            "name: other-skill\n"
            "description: Single sentence.\n"
            "---\n"
        )
        errors = validate_skill_markdown(content, "hook-writer")
        self.assertTrue(any("does not match parent directory name" in err for err in errors))

    def test_empty_and_multi_sentence_descriptions_rejected(self) -> None:
        empty_desc = "---\nname: hook-writer\ndescription: \n---\n"
        self.assertTrue(
            any("non-empty" in err for err in validate_skill_markdown(empty_desc, "hook-writer"))
        )

        two_sentences = (
            "---\n"
            "name: hook-writer\n"
            "description: Writes short-form hooks. Also scores them.\n"
            "---\n"
        )
        self.assertTrue(
            any(
                "single sentence" in err
                for err in validate_skill_markdown(two_sentences, "hook-writer")
            )
        )

        question_plus_answer = (
            "---\n"
            "name: hook-writer\n"
            "description: Need a stronger opening? Use this skill.\n"
            "---\n"
        )
        self.assertTrue(
            any(
                "single sentence" in err
                for err in validate_skill_markdown(question_plus_answer, "hook-writer")
            )
        )

    def test_line_count_boundary(self) -> None:
        header = "---\nname: hook-writer\ndescription: Single sentence.\n---\n"
        exact_200 = header + ("line\n" * 196)
        self.assertEqual(len(exact_200.splitlines()), 200)
        self.assertEqual(validate_skill_markdown(exact_200, "hook-writer"), [])

        over_200 = header + ("line\n" * 197)
        self.assertEqual(len(over_200.splitlines()), 201)
        errors = validate_skill_markdown(over_200, "hook-writer")
        self.assertTrue(any("exceeds maximum of 200" in err for err in errors))

    def test_malformed_frontmatter_values_rejected(self) -> None:
        cases = [
            "---\nname: hook-writer\ndescription: \"unclosed quote\n---\n",
            "---\nname: hook-writer\ndescription: [a, b]\n---\n",
            "---\nname: hook-writer\ndescription:\n  - item\n---\n",
            "---\nnot a valid line\n---\n",
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertTrue(validate_skill_markdown(case, "hook-writer"))

    def test_vendor_model_matcher(self) -> None:
        self.assertEqual(
            find_vendor_model_matches("Use Claude, GPT-4o, Gemini, and ElevenLabs."),
            ["Claude", "GPT-4o", "Gemini", "ElevenLabs"],
        )
        self.assertEqual(
            find_vendor_model_matches("Encode audio with libopus and aac at 48kHz."),
            [],
        )


if __name__ == "__main__":
    unittest.main()
