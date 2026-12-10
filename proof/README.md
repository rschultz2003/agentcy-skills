# M2 Proof Reports: End-to-End Verification on Synthetic Footage

This directory records the before-and-after verification results of running both `hook-writer` (`check_hooks.py --handoff`) and the full local offline `reel-editor` pipeline on **3 synthetic talking clips generated specifically for verification**.

## Provenance and Privacy

- All 3 clips are **synthetic talking footage** built exclusively for this proof run: spoken scripts synthesized locally with macOS `say` (normalized to 16kHz mono PCM) over clean solid-color `ffmpeg` frames (zero burned-in digits, zero third-party media, zero dataset footage).
- Every video, audio, overlay PNG, and intermediate work file lived inside a `tempfile.TemporaryDirectory()` deleted immediately after scoring. **Zero media files** enter the repository or git history.
- Every number below and in the individual reports comes verbatim from running the real offline scripts (`inspect_clip.py`, `transcribe.py --model small --language en` with `local_files_only=True`, `plan_edit.py`, `cut.py`, `reframe.py`, `title.py`, `captions.py`, `overlays.py`, `render.py`, and `score.py`). Temporary directory prefixes in the `Video:` lines were replaced with relative filenames (`raw_clip_0N.mp4` / `final_clip_0N.mp4`) without modifying any measured value or the closing disclaimer.

## Before / After Summary Across All 3 Clips

| Clip | Niche & Features Exercised | Aspect Ratio (Before -> After) | Duration (Before -> After) | Silence Share (Before -> After) | Longest Pause (Before -> After) | Pauses > 0.4s (Before -> After) | Title (Frame 1) | Captions (Cues & Gaps) | Report |
|---|---|---|---|---|---|---|---|---|---|
| Clip 1 | Dev tools: hook move from end to front, filler removal, plain captions, 1 synthetic chart overlay PNG | `1280x720` (16:9) -> `1080x1920` (9:16) | `35.85s` -> `26.80s` | `30.7%` (`11.00s`) -> `4.7%` (`1.26s`, `-26.0 pp`) | `2.10s` -> `0.35s` | `8` -> `0` | `PRESENT (verified on frame 1)` | `PRESENT (verified 3/3 cues, 2/2 gaps clear)` `[plain]` | [clip-01-dev-tools.md](clip-01-dev-tools.md) |
| Clip 2 | Personal finance: 9:16 passthrough, word-by-word highlight captions, silence removal | `1080x1920` (9:16) -> `1080x1920` (9:16) | `32.27s` -> `24.20s` | `30.6%` (`9.87s`) -> `5.7%` (`1.38s`, `-24.9 pp`) | `2.10s` -> `0.33s` | `6` -> `0` | `PRESENT (verified on frame 1)` | `PRESENT (verified 3/3 cues, 2/2 gaps clear)` `[highlight]` | [clip-02-finance.md](clip-02-finance.md) |
| Clip 3 | Home cooking: 16:9 to 9:16 reframe, plain captions, 2 punch-in zoom spans, frame-1 title | `1280x720` (16:9) -> `1080x1920` (9:16) | `28.47s` -> `20.67s` | `33.0%` (`9.41s`) -> `5.9%` (`1.23s`, `-27.1 pp`) | `2.12s` -> `0.37s` | `5` -> `0` | `PRESENT (verified on frame 1)` | `PRESENT (verified 3/3 cues, 2/2 gaps clear)` `[plain]` | [clip-03-cooking.md](clip-03-cooking.md) |

## Verification Checklist

Across all 3 finished clips:

- `hook.json` validated cleanly with `skills/hook-writer/scripts/check_hooks.py --handoff` (`OK`).
- Local offline speech transcription (`transcribe.py --model small --language en`, `local_files_only=True`) produced word-level timestamps with zero network calls.
- Every finished clip verified as `1080x1920 (9:16 vertical)` with audio `PRESENT`.
- Frame-1 title pixel check passed (`PRESENT (verified on frame 1)`).
- Caption pixel check passed on all sampled cues (`3/3`) and cleared all sampled inter-cue/tail gaps (`2/2`).
- Silence share dropped by 24.9 to 27.1 percentage points per clip, bringing `Pauses > 0.4s` down to `0` on all 3 clips.
- All 3 clips stay short synthetic test runs (20 to 27s) and therefore intentionally trigger the non-forcing duration warning (`OUTSIDE 45 to 90s (warning)`).
- Every scorecard ends verbatim with: `This checks the baseline edit that viral small-account videos share. It does not predict views.`
