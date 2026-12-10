# M2 Proof Report: Clip 03 (Home Cooking)

- **Source type**: Synthetic talking footage generated specifically for verification (locally synthesized speech via macOS `say` over a clean `1280x720` solid `#2b211c` frame, 30 fps, zero third-party or dataset media).
- **Scenario**: Landscape 16:9 home cooking clip about pounding chicken breast to an even three-quarter-inch thickness and pulling at 165 degrees on an instant thermometer, containing 3 deliberate 1.7 to 1.9s internal pauses plus lead/tail silence.
- **Features exercised**: `hook-writer` JSON handoff (`--hook-json`), 16:9 to 9:16 vertical reframe, silence removal, frame-1 title, plain burned-in captions, and 2 punch-in zoom windows (`--zoom-lines 4.0:7.5:1.15 10.5:14.0:1.15`).

## Validated Handoff (`hook.json`)

Verified via `python3 skills/hook-writer/scripts/check_hooks.py --handoff hook.json` -> `OK`.

```json
{
  "hook_line": "The biggest mistake with chicken breast happens before the pan heats.",
  "title_text": "The mistake before the pan heats",
  "hook_type": "bold claim",
  "ending_note": "Close on the payoff: Pull at 165 degrees on an instant thermometer and rest five minutes so every slice stays juicy."
}
```

## Pipeline Settings

- **Inspection**: `inspect_clip.py raw_clip_03.mp4 --out work/inspect.json` (`1280x720`, horizontal, 30 fps, `28.47s`, audio present)
- **Offline transcription**: `transcribe.py raw_clip_03.mp4 --out work/transcript.json --model small --language en` (`66` words transcribed offline with `local_files_only=True`)
- **Planning**: `plan_edit.py --video raw_clip_03.mp4 --transcript work/transcript.json --inspect work/inspect.json --hook-json hook.json --caption-style plain --zoom-lines 4.0:7.5:1.15 10.5:14.0:1.15 --out work/edl.json`
  - EDL summary: `5` kept segments, `20.67s` output duration (`7.80s` removed from `28.47s`), `64` remapped words, `hook_move.applied = true` (matched the opening sentence already at the start of the clip), `0` overlays, `2` punch-in zoom spans (`4.0:7.5:1.15`, `10.5:14.0:1.15`), `caption_style = plain`.
- **Stage prep & render**: `cut.py` -> `reframe.py` -> `title.py` -> `captions.py` -> `overlays.py` -> `render.py --out final_clip_03.mp4`
- **Scoring**: `score.py raw_clip_03.mp4` (Before) and `score.py final_clip_03.mp4 --source raw_clip_03.mp4` (After)

## Before Scorecard (`raw_clip_03.mp4`)

```text
=== Reel Editor Baseline Scorecard ===
Video:              raw_clip_03.mp4
Format:             1280x720 (not 9:16)
Audio:              PRESENT
Duration:           28.47s [OUTSIDE 45 to 90s (warning)] (median 65s, middle half 45 to 93s; small accounts median 59s, 46 to 76s)

Baseline items (small-account table stakes):
  Title on frame 1: not verified (no render manifest) (69 of 81; 25 of 25 small accounts)
  Captions:         not verified (no render manifest) (64 of 81; 24 of 25 small accounts; plain 43 vs highlight 21)
  Overlays/b-roll:  not verified (no render manifest) (57 of 81; 21 of 25 small accounts)

Pacing and silence stats:
  Silence share:    33.0% (9.41s total)
  Longest pause:    2.12s (default cap 0.40s, not measured)
  Pauses > 0.4s:    5

This checks the baseline edit that viral small-account videos share. It does not predict views.
```

## After Scorecard (`final_clip_03.mp4`)

```text
=== Reel Editor Baseline Scorecard ===
Video:              final_clip_03.mp4
Format:             1080x1920 (9:16 vertical)
Audio:              PRESENT
Duration:           20.67s [OUTSIDE 45 to 90s (warning)] (median 65s, middle half 45 to 93s; small accounts median 59s, 46 to 76s)

Baseline items (small-account table stakes):
  Title on frame 1: PRESENT (verified on frame 1) (69 of 81; 25 of 25 small accounts)
  Captions:         PRESENT (verified 3/3 cues, 2/2 gaps clear) [style: plain] (64 of 81; 24 of 25 small accounts; plain 43 vs highlight 21)
  Overlays/b-roll:  ABSENT (none supplied) (57 of 81; 21 of 25 small accounts)

Pacing and silence stats:
  Silence share:    5.9% (1.23s total)
  Longest pause:    0.37s (default cap 0.40s, not measured)
  Pauses > 0.4s:    0
  Source silence:   33.0% (9.41s) -> removed 8.18s (+27.1 pp)
  Font used:        /System/Library/Fonts/Supplemental/Arial Bold.ttf

This checks the baseline edit that viral small-account videos share. It does not predict views.
```
