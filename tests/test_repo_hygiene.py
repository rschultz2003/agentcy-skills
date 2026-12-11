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

BANNED_CLAIM_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = (
    *(
        (
            phrase,
            re.compile(
                r"\b" + r"\s+".join(re.escape(word) for word in phrase.split()) + r"\b",
                re.IGNORECASE,
            ),
        )
        for phrase in BANNED_CLAIM_PHRASES
    ),
    (
        "causal viral claim",
        re.compile(
            r"\b(?:"
            r"(?:makes?|causes?|forces?)\s+"
            r"(?:a\s+|any\s+|your\s+|this\s+|the\s+)?"
            r"(?:videos?|reels?|shorts?|clips?|posts?)\s+(?:to\s+)?go\s+viral"
            r"|will\s+make\s+(?:it|(?:your|a|this|the)\s+(?:video|reel|short|clip|post))\s+go\s+viral"
            r"|turns?\s+(?:any\s+|your\s+|a\s+|this\s+|the\s+)?"
            r"(?:videos?|reels?|shorts?|clips?|posts?)\s+viral"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        "percentage uplift claim",
        re.compile(
            r"\b(?:"
            r"(?:increases?|boosts?|lifts?|raises?|improves?|grows?)\s+"
            r"(?:(?:your|video|reel|short|clip|average|overall|total|typical|viewer)\s+){0,2}"
            r"(?:views|reach|retention|engagement|watch\s+time)\s+by\s+\d+(?:\.\d+)?%"
            r"|\d+(?:\.\d+)?%\s+(?:more|higher|greater|extra)\s+"
            r"(?:views|reach|retention|engagement|watch\s+time)\b"
            r")",
            re.IGNORECASE,
        ),
    ),
    (
        "multiplier uplift claim",
        re.compile(
            r"\b(?:"
            r"\d+(?:\.\d+)?x\s+(?:more|higher|greater|extra)\s+"
            r"(?:views|reach|retention|engagement|watch\s+time)"
            r"|\d+(?:\.\d+)?x\s+your\s+"
            r"(?:views|reach|retention|engagement|watch\s+time)"
            r")\b",
            re.IGNORECASE,
        ),
    ),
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
    r"claude|anthropic|openai|chatgpt|codex|grok|gemini|"
    r"gpt-\d\w*|sonnet|haiku|elevenlabs|higgsfield|"
    r"github\s+copilot|copilot|windsurf|aider|cline|"
    r"cursor\s+(?:ide|editor|agent|app|rules)"
    r"|(?:in|with|using|for)\s+cursor\b"
    r"|opus\s+\d(?:\.\d+)?"
    r")\b",
    re.IGNORECASE,
)

SKILL_ALLOWED_KEYS = frozenset({"name", "description"})
SKILL_MAX_LINES = 200

_FRONTMATTER_KEY_RE = re.compile(r"^([A-Za-z0-9_-]+)\s*:(?:\s|$)(.*)$")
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


_YAML_NON_STRING_SCALAR_RE = re.compile(
    r"^(?:"
    r"true|false|yes|no|on|off|null|~"
    r"|[+-]?[0-9](?:_?[0-9])*(?:[eE][+-]?[0-9]+)?"
    r"|[+-]?(?:[0-9](?:_?[0-9])*\.(?:[0-9](?:_?[0-9])*)?|\.[0-9](?:_?[0-9])*)(?:[eE][+-]?[0-9]+)?"
    r"|[+-]?(?:\.inf|\.nan)"
    r"|[+-]?0x[0-9a-fA-F_]+|[+-]?0o[0-7_]+"
    r"|\d{4}-\d{2}-\d{2}(?:[Tt ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[Zz]|[+-]\d{2}:?\d{2})?)?"
    r")$",
    re.IGNORECASE,
)

_DOUBLE_QUOTE_SIMPLE_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
}


def _parse_double_quoted_scalar(raw: str) -> str:
    """Parse a single-line YAML double-quoted scalar with strict escape validation."""
    chars: list[str] = []
    idx = 1
    length = len(raw)
    while idx < length:
        ch = raw[idx]
        if ch == "\\":
            if idx + 1 >= length:
                raise ValueError(f"Trailing backslash in double-quoted scalar: {raw!r}")
            esc = raw[idx + 1]
            if esc in _DOUBLE_QUOTE_SIMPLE_ESCAPES:
                chars.append(_DOUBLE_QUOTE_SIMPLE_ESCAPES[esc])
                idx += 2
                continue
            if esc in ("x", "u", "U"):
                hex_len = {"x": 2, "u": 4, "U": 8}[esc]
                hex_part = raw[idx + 2 : idx + 2 + hex_len]
                if len(hex_part) != hex_len or not re.fullmatch(r"[0-9a-fA-F]+", hex_part):
                    raise ValueError(f"Invalid hex escape '\\{esc}{hex_part}' in scalar: {raw!r}")
                chars.append(chr(int(hex_part, 16)))
                idx += 2 + hex_len
                continue
            raise ValueError(f"Invalid escape sequence '\\{esc}' in double-quoted scalar: {raw!r}")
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
    """Strip a YAML comment at start of value or preceded by whitespace from a plain scalar."""
    if value.startswith("#"):
        return ""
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

        if raw_val == "" or raw_val.startswith("#"):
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
        if _YAML_NON_STRING_SCALAR_RE.match(joined):
            raise ValueError(
                f"Frontmatter key {key!r} must be a string scalar, not YAML literal {joined!r}"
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


def find_banned_claims(text: str) -> list[str]:
    """Return labels of banned claim patterns matched in text."""
    return [label for label, pattern in BANNED_CLAIM_REGEXES if pattern.search(text)]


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

    def test_no_em_dashes_in_commit_messages(self) -> None:
        result = subprocess.run(
            ["git", "log", "--format=%B"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertNotIn(
            EM_DASH,
            result.stdout,
            "Unicode em dash (U+2014) found in git commit messages",
        )

    def test_no_banned_claim_phrases_in_tracked_files(self) -> None:
        violations: list[str] = []
        for rel_path in git_tracked_files():
            if rel_path in BANNED_CLAIMS_ALLOWLIST:
                continue
            text = read_utf8_text(REPO_ROOT / rel_path)
            if text is None:
                continue
            for label in find_banned_claims(text):
                violations.append(f"{rel_path}: matched banned claim {label!r}")
        self.assertEqual(
            violations,
            [],
            "Banned claim phrases found outside allowlist:\n" + "\n".join(violations),
        )

    def test_skill_markdown_contracts(self) -> None:
        tracked = git_tracked_files()
        tracked_set = set(tracked)
        skill_dirs = sorted(
            {
                PurePosixPath(rel).parts[1]
                for rel in tracked
                if len(PurePosixPath(rel).parts) >= 3 and PurePosixPath(rel).parts[0] == "skills"
            }
        )
        if not skill_dirs:
            return

        violations: list[str] = []
        for skill_name in skill_dirs:
            skill_md = REPO_ROOT / "skills" / skill_name / "SKILL.md"
            rel = f"skills/{skill_name}/SKILL.md"
            if rel not in tracked_set:
                violations.append(f"{rel}: missing required SKILL.md manifest in git index")
                continue
            if not skill_md.is_file():
                violations.append(f"{rel}: missing required SKILL.md manifest")
                continue
            content = skill_md.read_text(encoding="utf-8")
            errors = validate_skill_markdown(content, skill_name)
            for error in errors:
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
            "argument-hint: topic\n"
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
            "---\nname: hook-writer\ndescription: \"bad \\q escape\"\n---\n",
            "---\nname: hook-writer\ndescription: # TODO\n---\n",
            "---\nname: hook-writer\ndescription: false\n---\n",
            "---\nname: hook-writer\ndescription: 123\n---\n",
            "---\nname: hook-writer\ndescription: 2026-12-11\n---\n",
            "---\nname: hook-writer\ndescription: 1_000\n---\n",
            "---\nname: hook-writer\ndescription: 012\n---\n",
            "---\nname: hook-writer\ndescription: 1e3\n---\n",
            "---\nname: hook-writer\ndescription: 1.5e-2\n---\n",
            "---\nname:hook-writer\ndescription: Single sentence.\n---\n",
            "---\nname: hook-writer\ndescription: [a, b]\n---\n",
            "---\nname: hook-writer\ndescription:\n  - item\n---\n",
            "---\nnot a valid line\n---\n",
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertTrue(validate_skill_markdown(case, "hook-writer"))

    def test_banned_claims_matcher(self) -> None:
        self.assertTrue(find_banned_claims("This edit makes your video go viral."))
        self.assertTrue(find_banned_claims("This edit makes your reel go viral."))
        self.assertTrue(find_banned_claims("This edit makes your short go viral."))
        self.assertTrue(find_banned_claims("This edit makes your clip go viral."))
        self.assertTrue(find_banned_claims("This edit increases views by 30%."))
        self.assertTrue(find_banned_claims("This edit increases average retention by 30%."))
        self.assertTrue(find_banned_claims("Get 25% more retention automatically."))
        self.assertTrue(find_banned_claims("Get 2x more views with this cut."))
        self.assertTrue(find_banned_claims("Unlock 3x higher reach on every upload."))
        self.assertEqual(
            find_banned_claims(
                "69 of 81 videos (85%) had on-screen text in the first second; "
                "no edit separated hits from ordinary videos."
            ),
            [],
        )
        self.assertEqual(
            find_banned_claims(
                "Small accounts averaged 14x their follower count and "
                "one clip reached 81x its followers."
            ),
            [],
        )

    def test_vendor_model_matcher(self) -> None:
        self.assertEqual(
            find_vendor_model_matches(
                "Use Claude, GPT-4o, Gemini, GitHub Copilot, Opus 5.5, and ElevenLabs in Cursor."
            ),
            ["Claude", "GPT-4o", "Gemini", "GitHub Copilot", "Opus 5.5", "ElevenLabs", "in Cursor"],
        )
        self.assertEqual(
            find_vendor_model_matches(
                "Move the cursor to the cut point and encode audio with Opus or libopus at 48kHz."
            ),
            [],
        )


class TestRunRuffLocking(unittest.TestCase):
    """Concurrency and SIGKILL recovery tests for scripts/run_ruff.sh kernel flock."""

    def _make_fake_bin_env(self, tmp: Path, log_file: Path) -> dict[str, str]:
        import os
        import sys

        fake_bin = tmp / "fake_bin"
        fake_bin.mkdir(parents=True, exist_ok=True)
        real_python = sys.executable

        # Minimal python3 wrapper: passes through real python3 except `-m venv <stage>`
        # which creates a tiny offline stub pip+ruff and logs each initialization.
        py_shim = fake_bin / "python3"
        py_shim.write_text(
            f"#!{real_python}\n"
            "import os, stat, sys, time\n"
            "from pathlib import Path\n"
            f"REAL_PY = {real_python!r}\n"
            f"LOG_FILE = Path({str(log_file)!r})\n"
            "if len(sys.argv) >= 4 and sys.argv[1] == '-m' and sys.argv[2] == 'venv':\n"
            "    stage = Path(sys.argv[3])\n"
            "    bin_dir = stage / 'bin'\n"
            "    bin_dir.mkdir(parents=True, exist_ok=True)\n"
            "    time.sleep(0.25)\n"
            "    with LOG_FILE.open('a', encoding='utf-8') as fh:\n"
            "        fh.write(f'init:{os.getpid()}\\n')\n"
            "    pip_bin = bin_dir / 'pip'\n"
            "    pip_bin.write_text('#!/bin/sh\\nexit 0\\n', encoding='utf-8')\n"
            "    pip_bin.chmod(pip_bin.stat().st_mode | stat.S_IXUSR)\n"
            "    ruff_bin = bin_dir / 'ruff'\n"
            "    ruff_bin.write_text('#!/bin/sh\\necho stub-ruff-ok\\n', encoding='utf-8')\n"
            "    ruff_bin.chmod(ruff_bin.stat().st_mode | stat.S_IXUSR)\n"
            "    raise SystemExit(0)\n"
            "os.execv(REAL_PY, [REAL_PY, *sys.argv[1:]])\n",
            encoding="utf-8",
        )
        py_shim.chmod(0o755)

        # Keep standard POSIX utilities on PATH without any preinstalled `ruff`.
        env = dict(os.environ)
        env["TMPDIR"] = str(tmp)
        env["PATH"] = f"{fake_bin}:/usr/bin:/bin"
        return env

    def test_two_concurrent_waiters_initialize_once(self) -> None:
        import tempfile

        run_ruff = REPO_ROOT / "scripts" / "run_ruff.sh"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_file = tmp / "init.log"
            env = self._make_fake_bin_env(tmp, log_file)

            p1 = subprocess.Popen(
                ["bash", str(run_ruff)],
                cwd=REPO_ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            p2 = subprocess.Popen(
                ["bash", str(run_ruff)],
                cwd=REPO_ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            out1, err1 = p1.communicate(timeout=15)
            out2, err2 = p2.communicate(timeout=15)

            self.assertEqual(p1.returncode, 0, f"waiter 1 failed: {err1}")
            self.assertEqual(p2.returncode, 0, f"waiter 2 failed: {err2}")
            self.assertIn("stub-ruff-ok", out1)
            self.assertIn("stub-ruff-ok", out2)
            init_lines = log_file.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(init_lines), 1, f"expected single init, got: {init_lines}")

    def test_sigkill_holder_releases_lock_for_waiter(self) -> None:
        import os
        import signal
        import sys
        import tempfile
        import time

        run_ruff = REPO_ROOT / "scripts" / "run_ruff.sh"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_file = tmp / "init.log"
            env = self._make_fake_bin_env(tmp, log_file)
            cache_root = tmp / f"agentcy-skills-ruff-{os.getuid()}"
            cache_root.mkdir(parents=True, exist_ok=True)
            lock_file = cache_root / "init.lock"
            ready_file = tmp / "holder_ready"

            holder = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    (
                        "import fcntl, sys, time; from pathlib import Path; "
                        "fh = Path(sys.argv[1]).open('a+b'); "
                        "fcntl.flock(fh.fileno(), fcntl.LOCK_EX); "
                        "Path(sys.argv[2]).write_text('ready'); "
                        "time.sleep(30)"
                    ),
                    str(lock_file),
                    str(ready_file),
                ]
            )
            try:
                deadline = time.monotonic() + 5.0
                while not ready_file.exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(ready_file.exists(), "lock holder did not acquire lock in time")

                waiter = subprocess.Popen(
                    ["bash", str(run_ruff)],
                    cwd=REPO_ROOT,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                time.sleep(0.2)
                os.kill(holder.pid, signal.SIGKILL)
                holder.wait(timeout=5)

                out, err = waiter.communicate(timeout=10)
                self.assertEqual(waiter.returncode, 0, f"waiter after SIGKILL failed: {err}")
                self.assertIn("stub-ruff-ok", out)
            finally:
                if holder.poll() is None:
                    holder.kill()
                    holder.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
