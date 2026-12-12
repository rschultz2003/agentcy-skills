# Specification: agentcy-skills

> **Status: version 1 record.** This is the brief the first version was built from, kept for history. Sections 1 and 2 (scope, constraints, claims policy, privacy) still hold. The descriptions of `hook-writer` and of the `reel-editor` scripts below describe version 1 and were replaced on 12 Dec 2026. For how the skills work now, read their `SKILL.md` files. For why they changed, read `DECISIONS.md`.

Testable requirements for `rschultz2003/agentcy-skills` v1, derived from the project handoff brief.

## 1. Product scope

A public, MIT-licensed repository shipping two cross-agent skills and the underlying research dataset:

- `skills/hook-writer/`: finds, writes, and scores short-form video openings.
- `skills/reel-editor/`: turns raw talking footage into a finished 9:16 vertical video with the baseline edit shared by small-account breakout videos, plus a scorecard.
- `research/`: dataset, deterministic recount script, methodology, findings, and anonymized hit-vs-ordinary comparison.

Out of scope for v1: public web tools, drafted social posts, roadmap skills (listed as one-line stubs in `README.md` only), and modifications to private skills on disk.

## 2. Repository and quality constraints

1. **No em dashes**: Zero Unicode em dashes (`U+2014`) in tracked files, commit messages, and PR titles.
2. **No paid services**: Every script runs free and locally on a standard laptop. No network calls at edit time.
3. **Never fabricate**: Every published count comes from `research/scripts/recount.py`. Unmeasured settings are labelled `default, not measured` or `heuristic, not measured`.
4. **Claims policy**:
   - Allowed: describing what the 81 viral videos have in common, the baseline edit small-account breakouts share, and that the 17-creator comparison showed the same packaging on hits and ordinary videos.
   - Banned outside policy/test allowlist: `proven to go viral`, `the viral formula`, `trained on viral videos`, `guaranteed`, causal viral claims, and percentage uplift claims.
5. **Privacy and third-party media**:
   - Zero media files (`.mp4`, `.mov`, `.mkv`, `.webm`, `.avi`, `.wav`, `.mp3`, `.m4a`, `.aac`, `.flac`) or third-party transcripts in the repository or git history.
   - `research/viral_videos.csv` removes the `why_it_worked` column.
   - `ordinary_videos.csv` and `tiktok_controls.csv` never enter the repository or git history.
   - `research/hit_vs_ordinary.md` publishes only aggregate counts and an anonymized Creator A to Q comparison table without exact hit durations that would re-identify handles from `viral_videos.csv`.
   - Non-English hooks remain translated as recorded and marked as translated.
   - Removal process documented in `CONTRIBUTING.md` (GitHub issue or `reuben@theagentcy.io`).
6. **Gitignore**: `.env*` is paired with explicit `!.env.example`. Media working directories are gitignored before any media work.

## 3. Cross-agent skill contract

Applies to every directory under `skills/`:

- `SKILL.md` frontmatter contains ONLY `name` and `description`.
- `description` is a single non-expert sentence stating when to use the skill.
- `SKILL.md` stays at or under 200 lines; detailed material lives in `references/`.
- Zero model names or vendor-specific agent/tool names anywhere under `skills/`.
- Every rule in `references/` cites its count and sample size or is labelled `default, not measured` / `heuristic, not measured`.
- Every skill folder is self-contained when copied standalone (e.g. via `npx skills add`); shared helper modules live inside that skill's `scripts/` directory.

## 4. Research contract (Workstream A)

- `research/viral_videos.csv`: 81 rows (46 Instagram, 35 X), `why_it_worked` removed.
- `research/scripts/recount.py`:
  - Standard-library Python only (no third-party packages).
  - Reads `research/viral_videos.csv` and optional `--ordinary PATH` (for regenerating hit-vs-ordinary aggregates when the local private file is provided).
  - Outputs deterministic `research/recount.json` and can regenerate/verify `research/findings.md` and marked stat blocks in `README.md`.
  - Uses explicit documented definitions: captions present (`captions != "none"`), b-roll/overlays present (non-empty value not starting with `"no"`), inclusive quartiles (`method="inclusive"`), ending category substring counts (non-exclusive; documented), and normalized format names stripping trailing `" (new)"`.
  - If any recount differs from the handoff brief, the recount wins and the difference is logged in `DECISIONS.md`.
- `research/findings.md`: generated from `recount.py` output.
- `research/METHOD.md`: documents collection sources, thresholds, AI agent collectors named plainly, Apify limit fallback to public listing sites + Instagram embed reads, 8-frame contact sheet + transcript inspection, and every weakness from section 4.4 of the brief.
- `research/hit_vs_ordinary.md`: aggregate comparison table for 17 paired creators (47 ordinary videos), headline finding ("no edit separated a creator's hit from their ordinary videos"), TikTok two-row control note kept separate, and anonymized Creator A to Q directional length table without re-identifying exact hit durations.

## 5. Skill contract: `hook-writer` (Workstream B)

Layout:
- `skills/hook-writer/SKILL.md`
- `skills/hook-writer/references/hook-types.md` (6 observed types with all-81 and small-account-25 counts, definitions, and 3 to 5 examples each)
- `skills/hook-writer/references/rubric.md` (labelled `heuristic, not measured` at top; criteria: specificity, curiosity gap, audience relevance, speakable under 3 seconds, payoff integrity; bait hook = automatic fail; never predicts views)
- `skills/hook-writer/references/examples.md` (short <=12-word hook lines from `viral_videos.csv` with creator handle and URL; excludes `unknown` rows; marks non-English rows as translated; no full transcripts)
- `skills/hook-writer/examples/`: 3 dry-run outputs across 3 distinct niches showing the full 5-step flow.

Flow:
1. Accept topic, transcript, or draft script (if transcript, list candidate opening lines).
2. Classify candidates into the 6 observed hook types.
3. Produce 5 options across at least 3 types, each <= 12 words, each paired with a first-second on-screen title.
4. Score with `references/rubric.md` and recommend one (fail any hook the content cannot pay off).
5. Suggest an ending that pays off the hook (citing 31 punchline/emotional line vs 18 CTA in the dataset).
6. Support emitting a structured handoff (`hook_line`, `title_text`, `ending_note`) that feeds `reel-editor`'s `plan_edit.py`.

## 6. Skill contract: `reel-editor` (Workstream C)

Layout:
- `skills/reel-editor/SKILL.md`
- `skills/reel-editor/references/rulebook.md` (defaults table citing dataset counts or `default, not measured`)
- `skills/reel-editor/references/formats.md` (6 formats with n >= 5 from dataset; formats with n < 5 listed as "seen, too few to make rules")
- `skills/reel-editor/scripts/_lib.py` (shared pure logic and ffmpeg/font helpers inside the skill folder)
- 11 standalone CLI scripts under `skills/reel-editor/scripts/`:
  1. `setup.py`: checks Python 3, ffmpeg (and required filters/encoders), Pillow >= 10.1, faster-whisper, and local Whisper `small` model cache; prints exact install commands for anything missing; `--download-model` fetches the model ahead of time so editing is 100% offline.
  2. `inspect_clip.py`: probes duration, resolution, rotation-aware display orientation, fps, audio presence; optionally exports sample frames for crop inspection.
  3. `transcribe.py`: local faster-whisper (`small` default, `local_files_only=True`) word-level timestamps to JSON (`{"language": ..., "duration": ..., "words": [{"text", "start", "end"}]}`). Fails with exact `setup.py` command if model is not cached locally.
  4. `plan_edit.py`: generates `edl.json` from clip inspection, silence detection (`-40dB`, max kept pause `0.4s`, safe word-tail padding), transcript filler spans, optional `--hook-line` / `--hook-json` (moves chosen opening segment to front; off by default), `--title`, `--caption-style` (`plain` default, `highlight` optional), `--overlays`, and optional `--zoom-lines`. Computes mathematically remapped output word timestamps and warns (never forces) if output duration is outside 45 to 90s. Nothing renders before `edl.json` exists.
  5. `cut.py`: executes silence/filler removal and hook move from `edl.json`; supports standalone (`--out`) or pipeline asset mode (`--work-dir`). Uses frame-grid snapping, VFR normalization, short audio fades, and ffmpeg `concat` filter via `-filter_complex_script` for A/V sync.
  6. `reframe.py`: reframes to 9:16 (1080x1920) with configurable `--x-offset` (static crop, default, not measured); supports standalone or pipeline layer-spec mode.
  7. `title.py`: renders fixed on-screen title PNG from frame 1 via Pillow with font fallback chain; supports standalone burn-in or pipeline layer-spec mode.
  8. `captions.py`: chunks remapped words (default 3 words, lower-middle, plain style; optional word-by-word highlight) into strip PNGs + ffconcat manifest; supports standalone burn-in or pipeline layer-spec mode.
  9. `overlays.py`: prepares user-supplied image or clip overlays at marked points; supports standalone or pipeline layer-spec mode.
  10. `render.py`: single-encode compositor combining segments, reframe, optional punch-in zooms, overlays, title, and captions via `-filter_complex_script` and `+faststart`; refuses to overwrite the source file; writes `render_manifest.json`.
  11. `score.py`: re-inspects the video via ffprobe + silencedetect + pixel checks (using `render_manifest.json` when available, or labelled `not verified` / heuristic without a manifest); prints baseline item status with dataset counts, length, silence removed, pause stats, font used, and ends verbatim with:
      `This checks the baseline edit that viral small-account videos share. It does not predict views.`

## 7. Verification, CI, and publish gate

- **Required check (`verify` / `Check`)**: runs in under 2 minutes with no heavy media/ML dependencies (`ffmpeg`, `faster-whisper` not required):
  - `ruff check .`
  - Pure-logic unit tests: silence detection parser, filler/EDL generation + hook move + timestamp remapping, caption chunking, `recount.py` against a realistic 32-column synthetic fixture CSV, scorecard formatting + verbatim footer check.
  - Repo hygiene tests: `SKILL.md` frontmatter/length/vendor-name validation, banned-claims grep, em-dash check (files + commits), `.gitignore` check, media/private-CSV leak check, and `recount.json` / `findings.md` / `README.md` consistency check.
- **Pipeline test (non-required)**: generates a synthetic clip (solid/color bars with no burned-in digits + generated speech with deliberate pauses), runs the full `reel-editor` pipeline, and asserts 9:16 output, frame-1 title present, captions present, silence share dropped, and scorecard output (plus negative-control tests with `--no-title` and `--no-captions`).
- **Publish gate (M4)**:
  1. Full git history scan finds zero media files, zero secrets, zero `ordinary_videos.csv` / `tiktok_controls.csv`, and zero ordinary reel URLs/handles from the private comparison set.
  2. Banned-claims and em-dash scans are clean across the repo.
  3. Every number in `README.md` and `research/findings.md` matches `research/scripts/recount.py`.
  4. Fresh clone test runs `setup.py`, edits a synthetic clip, and prints a scorecard.
  5. Both skills executed end to end by at least two different agents, recorded in `README.md`.
  6. `npx skills add` tested before and immediately after making the repository public.
