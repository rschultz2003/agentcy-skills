# M2 Proof Report: Clip 01 (Developer Tools)

- **Source type**: Synthetic talking footage generated specifically for verification (locally synthesized speech via macOS `say` over a clean `1280x720` solid `#16213e` frame, 30 fps, zero third-party or dataset media).
- **Scenario**: Landscape 16:9 developer tools clip about fixing a slow Postgres checkout query, containing 3 deliberate 1.7 to 1.9s internal pauses, lead/tail silence, a spoken `"Um."` filler, and the strongest hook line positioned near the end of the raw recording.
- **Features exercised**: `hook-writer` JSON handoff (`--hook-json`), hook move from near the end of the raw clip to `t=0.0s`, filler excision, 16:9 to 9:16 vertical reframe, frame-1 title, plain burned-in captions, and 1 user-supplied synthetic latency bar-chart overlay PNG (`latency_chart.png@4.0:8.0`).

## Validated Handoff (`hook.json`)

Verified via `python3 skills/hook-writer/scripts/check_hooks.py --handoff hook.json` -> `OK`.

```json
{
  "hook_line": "One missing index cut our API from four seconds to 38 milliseconds.",
  "title_text": "4s to 38ms with one Postgres index",
  "hook_type": "number or result",
  "ending_note": "Close on the punchline: Same cheap server, zero new hardware, and I kept my eighty dollars a month."
}
```

## Pipeline Settings

- **Inspection**: `inspect_clip.py raw_clip_01.mp4 --out work/inspect.json` (`1280x720`, horizontal, 30 fps, `35.85s`, audio present)
- **Offline transcription**: `transcribe.py raw_clip_01.mp4 --out work/transcript.json --model small --language en` (`77` words transcribed offline with `local_files_only=True`, including `"Um."` and `"One missing index cut our API from 4 seconds to 38 milliseconds."`)
- **Planning**: `plan_edit.py --video raw_clip_01.mp4 --transcript work/transcript.json --inspect work/inspect.json --hook-json hook.json --caption-style plain --overlays latency_chart.png@4.0:8.0 --out work/edl.json`
  - EDL summary: `8` kept segments, `26.80s` output duration (`9.05s` removed from `35.85s`), `74` remapped words, `hook_move.applied = true`, `1` overlay, `caption_style = plain`.
- **Stage prep & render**: `cut.py` -> `reframe.py` -> `title.py` -> `captions.py` -> `overlays.py` -> `render.py --out final_clip_01.mp4`
- **Scoring**: `score.py raw_clip_01.mp4` (Before) and `score.py final_clip_01.mp4 --source raw_clip_01.mp4` (After)

## Before Scorecard (`raw_clip_01.mp4`)

```text
=== Reel Editor Baseline Scorecard ===
Video:              raw_clip_01.mp4
Format:             1280x720 (not 9:16)
Audio:              PRESENT
Duration:           35.85s [OUTSIDE 45 to 90s (warning)] (median 65s, middle half 45 to 93s; small accounts median 59s, 46 to 76s)

Baseline items (small-account table stakes):
  Title on frame 1: not verified (no render manifest) (69 of 81; 25 of 25 small accounts)
  Captions:         not verified (no render manifest) (64 of 81; 24 of 25 small accounts; plain 43 vs highlight 21)
  Overlays/b-roll:  not verified (no render manifest) (57 of 81; 21 of 25 small accounts)

Pacing and silence stats:
  Silence share:    30.7% (11.00s total)
  Longest pause:    2.10s (default cap 0.40s, not measured)
  Pauses > 0.4s:    8

This checks the baseline edit that viral small-account videos share. It does not predict views.
```

## After Scorecard (`final_clip_01.mp4`)

```text
=== Reel Editor Baseline Scorecard ===
Video:              final_clip_01.mp4
Format:             1080x1920 (9:16 vertical)
Audio:              PRESENT
Duration:           26.80s [OUTSIDE 45 to 90s (warning)] (median 65s, middle half 45 to 93s; small accounts median 59s, 46 to 76s)

Baseline items (small-account table stakes):
  Title on frame 1: PRESENT (verified on frame 1) (69 of 81; 25 of 25 small accounts)
  Captions:         PRESENT (verified 3/3 cues, 2/2 gaps clear) [style: plain] (64 of 81; 24 of 25 small accounts; plain 43 vs highlight 21)
  Overlays/b-roll:  PRESENT (1 user overlays) (57 of 81; 21 of 25 small accounts)

Pacing and silence stats:
  Silence share:    4.7% (1.26s total)
  Longest pause:    0.35s (default cap 0.40s, not measured)
  Pauses > 0.4s:    0
  Source silence:   30.7% (11.00s) -> removed 9.74s (+26.0 pp)
  Font used:        /System/Library/Fonts/Supplemental/Arial Bold.ttf

This checks the baseline edit that viral small-account videos share. It does not predict views.
```
