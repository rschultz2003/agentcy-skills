# agentcy-skills

Cross-agent skills for short-form video hooks and baseline editing, backed by public counts from 81 viral videos and a 17-creator comparison.

## Install

Install both skills with the cross-agent `skills` CLI (verified against this repository with `npx skills` CLI v1.10.1):

```bash
npx skills add rschultz2003/agentcy-skills
```

Or install one skill at a time:

```bash
npx skills add rschultz2003/agentcy-skills --skill hook-writer
npx skills add rschultz2003/agentcy-skills --skill reel-editor
```

Manual install: clone the repository and copy `skills/hook-writer/` and/or `skills/reel-editor/` into your agent's skills directory. Each skill folder is self-contained.

```bash
git clone https://github.com/rschultz2003/agentcy-skills.git
SKILLS_DIR="$HOME/.agents/skills"  # replace with your agent's skills directory
mkdir -p "$SKILLS_DIR"
cp -R agentcy-skills/skills/hook-writer agentcy-skills/skills/reel-editor "$SKILLS_DIR/"
```

## Headline finding

Across 17 small-account creators and 47 of their own ordinary Instagram Reels, no observed edit separated a creator's hit from their ordinary videos. The baseline edit (first-second text, burned-in captions, and visual inserts) appears to be table stakes for small accounts, while the idea and opening line remain an interpretation rather than a measured causal result.

<!-- BEGIN:RECOUNT_HIT_VS_ORDINARY_TABLE -->
| Edit | Hits (17) | Ordinary (47) |
| --- | --- | --- |
| Text in first second | 17 | 20 yes, 0 no, 27 not checked |
| Captions | 17 | 37 yes, 0 no, 10 not checked |
| B-roll or overlays | 14 | 32 yes, 0 no, 15 not checked |
<!-- END:RECOUNT_HIT_VS_ORDINARY_TABLE -->

Video length also showed no consistent direction against each creator's own controls: 8 of 17 hits were longer than every ordinary control from that creator, 6 were shorter than every control, and 3 fell within the control range. See [`research/hit_vs_ordinary.md`](research/hit_vs_ordinary.md) for the anonymized Creator A to Q breakdown.

## The two skills

### `hook-writer` ([`skills/hook-writer/SKILL.md`](skills/hook-writer/SKILL.md))

Given a topic brief, draft script, or raw transcript, `hook-writer` extracts candidate openings, classifies them into the six hook types observed in the 81-video set, writes 5 options across at least 3 types (each 12 words or fewer) paired with a first-second on-screen title, scores them with a heuristic rubric that auto-fails bait hooks the video cannot pay off, suggests a payoff ending, and outputs a structured `hook.json` handoff.

Example usage on a raw transcript (`work/transcript.json`) plus mechanical validation:

```text
Use hook-writer on work/transcript.json. Pick a verbatim opening line already spoken in the clip, pair it with a first-second title, and save the handoff JSON to hook.json.
```

```bash
python3 skills/hook-writer/scripts/check_hooks.py --handoff hook.json
```

Example validated `hook.json` produced by `hook-writer`:

```json
{
  "hook_line": "One missing index cut our API from four seconds to 38 milliseconds.",
  "title_text": "4s to 38ms with one Postgres index",
  "hook_type": "number or result",
  "ending_note": "Close on the punchline: Same cheap server, zero new hardware, and I kept my eighty dollars a month."
}
```

### `reel-editor` ([`skills/reel-editor/SKILL.md`](skills/reel-editor/SKILL.md))

Turns raw talking footage into a finished 1080x1920 vertical video with the baseline edit shared by small-account breakouts: silence and filler removal, optional hook move to frame 1 from `hook.json`, 9:16 reframing, fixed frame-1 title, burned-in captions (plain by default, word-by-word highlight optional), user-supplied overlays, single-encode export, and a re-inspected scorecard. Every stage is an individual local Python script with zero network calls at edit time.

Example usage connecting `hook.json` from `hook-writer` to a raw clip (`raw_clip_01.mp4`):

```bash
python3 skills/reel-editor/scripts/inspect_clip.py raw_clip_01.mp4 --out work/inspect.json
python3 skills/reel-editor/scripts/transcribe.py raw_clip_01.mp4 --out work/transcript.json --model small --language en
python3 skills/reel-editor/scripts/plan_edit.py --video raw_clip_01.mp4 --transcript work/transcript.json --inspect work/inspect.json --hook-json hook.json --overlays latency_chart.png@4.0:8.0 --out work/edl.json
python3 skills/reel-editor/scripts/cut.py --edl work/edl.json --work-dir work
python3 skills/reel-editor/scripts/reframe.py --edl work/edl.json --work-dir work
python3 skills/reel-editor/scripts/title.py --edl work/edl.json --work-dir work
python3 skills/reel-editor/scripts/captions.py --edl work/edl.json --work-dir work
python3 skills/reel-editor/scripts/overlays.py --edl work/edl.json --work-dir work
python3 skills/reel-editor/scripts/render.py --edl work/edl.json --work-dir work --out final_clip_01.mp4
python3 skills/reel-editor/scripts/score.py final_clip_01.mp4 --source raw_clip_01.mp4
```

## Before and after scorecard

The scorecards below come from a **synthetic talking clip generated for verification** (locally synthesized speech over a clean `1280x720` solid frame, with zero dataset or third-party footage). Clip 1 exercises the full `hook-writer` -> `reel-editor` flow: moving the strongest line from near the end of the clip to `t=0.0s`, excising a spoken filler and deliberate pauses, reframing 16:9 to 9:16, burning in the frame-1 title and plain captions, and placing one synthetic chart overlay PNG.

### Before (`raw_clip_01.mp4`)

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

### After (`final_clip_01.mp4`)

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

See [`proof/README.md`](proof/README.md) for the summary across all three synthetic verification clips (including [`proof/clip-01-dev-tools.md`](proof/clip-01-dev-tools.md)).

## How the research was done

Key weaknesses to read up front before drawing conclusions (see full details in [`research/METHOD.md`](research/METHOD.md)):

- **Hand-collected winners, weighted to large accounts:** videos were hand-collected rather than randomly sampled, and 56 of 81 come from accounts with 50k+ followers.
- **Partial ordinary-video coverage:** on the 47 ordinary controls, 27 first-second text fields, 10 caption fields, and 15 overlay fields were not checked; hook lines are known for 24 of 47 (visible text only) and hook types for 17 of 47.
- **Six small creators lack ordinary controls:** 6 of the 23 small creators (<50k) have no verified ordinary videos, including the only small X account.
- **Jump cuts under-counted:** pace came from automatic scene detection, which frequently misses jump cuts within the same framing.
- **Music coding is unreliable:** music was guessed from loudness in pauses between speech (22 of 81 unknown), so no editing rule was built from it.
- **8-frame visual coding and no frame-accurate timing:** caption word counts came from 8 frames per video; time to first word, exact cut count, pause lengths, words per minute, and title duration were not measured for any video.
- **Date drift and agent-only URL checks:** some Instagram post dates were decoded from reel IDs (with at least one differing by a few days), and URLs were verified by the collecting AI agents rather than independently.

All counts are recomputed deterministically from public posts by `research/scripts/recount.py`:

<!-- BEGIN:RECOUNT_SUMMARY_STATS -->
- **Dataset size:** 81 viral videos (46 Instagram, 35 X), including 25 from accounts under 50k followers.
- **On-screen text in first second:** 69 of 81 (25 of 25 small accounts).
- **Captions burned in:** 64 of 81 (24 of 25 small accounts; 43 plain vs 21 word-by-word highlight).
- **B-roll, inserts, or overlays:** 57 of 81 (21 of 25 small accounts).
- **Length:** median 65s (middle half 45 to 93s); small accounts median 59s (46 to 76s).
<!-- END:RECOUNT_SUMMARY_STATS -->

Full documentation and data:

- [`research/METHOD.md`](research/METHOD.md): collection process, platform thresholds, coding rules, and limitations.
- [`research/findings.md`](research/findings.md): full recounted tables across all 81 viral videos.
- [`research/hit_vs_ordinary.md`](research/hit_vs_ordinary.md): 17-creator paired comparison and anonymized Creator A to Q length table (raw ordinary-video rows are kept out of the public repo for creator privacy).
- [`research/viral_videos.csv`](research/viral_videos.csv): the 81 public viral rows with public counts (`why_it_worked` removed).

## Requirements and supported agents

### Requirements

- Python 3.10+
- `ffmpeg`
- `Pillow >= 10.1`
- `faster-whisper`

Everything is free and runs offline during editing after a one-time model download:

```bash
python3 skills/reel-editor/scripts/setup.py --check
python3 skills/reel-editor/scripts/setup.py --download-model --model small
```

### Supported agents

- **Tested end-to-end (both skills):** Claude Code, Codex, Antigravity.
- **Should work, untested:** Cursor, Grok, GitHub Copilot, OpenCode, and any agent that can read markdown files and run shell commands.

## Roadmap

- GEO audit skill: audit a site's visibility and citation readiness in generative search engines.
- Agency-grade design gates skill: review web layout, typography, and visual hierarchy before shipping.
- Ship-loop kit: repeatable plan, build, verify, and review workflow for coding agents.
- UGC prompt set: structured brief templates for short-form creator and user-generated video scripts.

## Credit

Built by Reuben Schultz (@reubendorje), The Agentcy, https://theagentcy.io.
