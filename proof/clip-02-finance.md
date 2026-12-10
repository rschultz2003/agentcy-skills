# M2 Proof Report: Clip 02 (Personal Finance)

- **Source type**: Synthetic talking footage generated specifically for verification (locally synthesized speech via macOS `say` over a clean `1080x1920` solid `#132a2e` frame, 30 fps, zero third-party or dataset media).
- **Scenario**: Vertical 9:16 personal finance clip about moving 30 percent of every freelance invoice into a dedicated quarterly tax savings bucket, containing 3 deliberate 1.7 to 1.9s internal pauses plus lead/tail silence.
- **Features exercised**: `hook-writer` JSON handoff (`--hook-json`), vertical 9:16 passthrough framing, silence removal, frame-1 title, and word-by-word highlight captions (`--caption-style highlight`).

## Validated Handoff (`hook.json`)

Verified via `python3 skills/hook-writer/scripts/check_hooks.py --handoff hook.json` -> `OK`.

```json
{
  "hook_line": "Move 30 percent of every freelance invoice before you spend anything.",
  "title_text": "The 30% freelance tax bucket rule",
  "hook_type": "number or result",
  "ending_note": "Close on the punchline: When quarterly estimated taxes come due, you stop paying taxes out of panic."
}
```

## Pipeline Settings

- **Inspection**: `inspect_clip.py raw_clip_02.mp4 --out work/inspect.json` (`1080x1920`, vertical, 30 fps, `32.27s`, audio present)
- **Offline transcription**: `transcribe.py raw_clip_02.mp4 --out work/transcript.json --model small --language en` (`74` words transcribed offline with `local_files_only=True`)
- **Planning**: `plan_edit.py --video raw_clip_02.mp4 --transcript work/transcript.json --inspect work/inspect.json --hook-json hook.json --caption-style highlight --out work/edl.json`
  - EDL summary: `6` kept segments, `24.20s` output duration (`8.07s` removed from `32.27s`), `69` remapped words, `hook_move.applied = true` (matched the opening sentence already at the start of the clip), `0` overlays, `caption_style = highlight`.
- **Stage prep & render**: `cut.py` -> `reframe.py` -> `title.py` -> `captions.py` -> `overlays.py` -> `render.py --out final_clip_02.mp4`
- **Scoring**: `score.py raw_clip_02.mp4` (Before) and `score.py final_clip_02.mp4 --source raw_clip_02.mp4` (After)

## Before Scorecard (`raw_clip_02.mp4`)

```text
=== Reel Editor Baseline Scorecard ===
Video:              raw_clip_02.mp4
Format:             1080x1920 (9:16 vertical)
Audio:              PRESENT
Duration:           32.27s [OUTSIDE 45 to 90s (warning)] (median 65s, middle half 45 to 93s; small accounts median 59s, 46 to 76s)

Baseline items (small-account table stakes):
  Title on frame 1: not verified (no render manifest) (69 of 81; 25 of 25 small accounts)
  Captions:         not verified (no render manifest) (64 of 81; 24 of 25 small accounts; plain 43 vs highlight 21)
  Overlays/b-roll:  not verified (no render manifest) (57 of 81; 21 of 25 small accounts)

Pacing and silence stats:
  Silence share:    30.6% (9.87s total)
  Longest pause:    2.10s (default cap 0.40s, not measured)
  Pauses > 0.4s:    6

This checks the baseline edit that viral small-account videos share. It does not predict views.
```

## After Scorecard (`final_clip_02.mp4`)

```text
=== Reel Editor Baseline Scorecard ===
Video:              final_clip_02.mp4
Format:             1080x1920 (9:16 vertical)
Audio:              PRESENT
Duration:           24.20s [OUTSIDE 45 to 90s (warning)] (median 65s, middle half 45 to 93s; small accounts median 59s, 46 to 76s)

Baseline items (small-account table stakes):
  Title on frame 1: PRESENT (verified on frame 1) (69 of 81; 25 of 25 small accounts)
  Captions:         PRESENT (verified 3/3 cues, 2/2 gaps clear) [style: highlight] (64 of 81; 24 of 25 small accounts; plain 43 vs highlight 21)
  Overlays/b-roll:  ABSENT (none supplied) (57 of 81; 21 of 25 small accounts)

Pacing and silence stats:
  Silence share:    5.7% (1.38s total)
  Longest pause:    0.33s (default cap 0.40s, not measured)
  Pauses > 0.4s:    0
  Source silence:   30.6% (9.87s) -> removed 8.49s (+24.9 pp)
  Font used:        /System/Library/Fonts/Supplemental/Arial Bold.ttf

This checks the baseline edit that viral small-account videos share. It does not predict views.
```
