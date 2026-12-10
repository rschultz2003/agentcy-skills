---
name: hook-writer
description: Find, write, and score short-form video openings and matching first-second on-screen titles from a topic, transcript, or draft script.
---

# Hook Writer

Produce the strongest opening line, first-second on-screen title, and payoff ending for a short-form talking video, and explain why the recommendation wins.

## Evidence and boundaries

- Dataset basis: 81 viral short-form videos (46 Instagram, 35 X), including 25 from small accounts under 50k followers.
- What the counts describe: what those 81 viral videos have in common.
- Comparison finding: across 17 small creators (17 hits vs 47 of their own ordinary videos), the baseline edit (first-second text, captions, overlays) was the same on both.
- Interpretation boundary: the claim that the idea and opening line separate hits from ordinary videos is an interpretation, not a measured causal result.
- Rubric boundary: the scoring rubric is a heuristic judgement aid for picking among drafts. Scores do not predict views.

## Inputs

Accept one of three starting points:

1. **Topic brief**: an idea, takeaway, or outline for a video not yet scripted.
2. **Draft script**: a written script whose opening needs sharpening.
3. **Raw transcript**: spoken text from an existing recording (plain text or timestamped JSON), where a stronger line may already sit later in the clip.

If the target viewer is not stated, infer the most concrete viewer the content serves and state that assumption before writing hooks.

## Workflow (5 steps)

### Step 1: Extract candidate openings

- **If the input is a transcript**: list every spoken line that could open the video, including strong lines buried in the middle or near the end that an editor could move to the front.
- **If the input is a draft script**: quote the current opening line plus 2 to 4 strong lines or facts from the body that could lead instead.
- **If the input is a topic brief**: state the core payoff (what the viewer actually gets by the end) and the intended audience in one line each.

### Step 2: Classify into the 6 observed hook types

Read [references/hook-types.md](references/hook-types.md) and classify each candidate line (or the input's natural angles) into one of the six hook types observed in the 81-video set:

- **Question** (21 of 81 overall; 8 of 25 small accounts)
- **Story open** (17 of 81; 6 of 25 small accounts)
- **Bold claim** (15 of 81; 4 of 25 small accounts)
- **Visual surprise** (13 of 81; 2 of 25 small accounts)
- **Contrarian take** (8 of 81; 1 of 25 small accounts)
- **Number or result** (7 of 81; 4 of 25 small accounts)

Load [references/examples.md](references/examples.md) when you need more real short examples across niches. Note that visual surprise skewed toward large accounts (11 of 13 over 50k followers), while questions, story opens, bold claims, and numbers or results made up 22 of the 25 small-account breakouts.

### Step 3: Write 5 options with matching first-second titles

Write **5 distinct opening options** spanning **at least 3 of the 6 hook types**:

- Keep every spoken hook line to **12 words or fewer** so it can be spoken cleanly in under 3 seconds.
- Use plain spoken language with zero throat-clearing ("Hey guys", "In today's video", "Here's the thing").
- When working from a raw transcript for editing, include at least one option that uses a verbatim line (<= 12 words) already spoken in the recording so it can be moved to the front without re-recording.
- Pair every option with a matching **first-second on-screen title**. First-second on-screen text appeared in 69 of 81 videos overall and 25 of 25 small-account videos. Keep the on-screen title readable on mute (8 words or fewer: heuristic default, not measured).

### Step 4: Score every option and recommend one

Read [references/rubric.md](references/rubric.md) and score all 5 options in a markdown table across the 5 criteria (1 to 5 each, max 25):

1. **Specificity**
2. **Curiosity gap**
3. **Audience relevance**
4. **Speakable under 3 seconds**
5. **Payoff integrity**

Apply these non-negotiable rules:

- Label the table as `heuristic, not measured` and state that scores do not predict views.
- **Hard fail on bait**: if the video content cannot genuinely deliver on the hook (Payoff integrity fail), mark the option `FAIL` regardless of total score and never recommend it.
- Recommend **one** winning option and explain in 2 to 3 plain sentences why it beats the other passing options.

### Step 5: Suggest a payoff ending

Write one concrete ending line or closing beat that directly pays off the open loop from the winning hook.

Dataset context for endings in the 81-video set (non-exclusive category counts):

- **Punchline or emotional line**: 31 of 81
- **Call to action**: 18 of 81
- **Hard cut**: 17 of 81

Endings in the dataset leaned toward a punchline or emotional line over a call to action (31 vs 18). Close the loop from the hook first; add a call to action only if there is a genuine next step that fits the video.

## Handoff to reel-editor

Finish every run with a compact JSON block that can be saved (for example as `hook.json`) and passed directly to `reel-editor` via `plan_edit.py --hook-json hook.json`:

```json
{
  "hook_line": "Exact spoken opening line (12 words or fewer)",
  "title_text": "Short first-second on-screen title",
  "hook_type": "question | story open | bold claim | visual surprise | contrarian take | number or result",
  "ending_note": "One-sentence payoff ending that closes the opening loop"
}
```

- When editing an existing clip from a transcript, set `hook_line` to the exact spoken phrase in the transcript if you want `reel-editor` to move that segment to the front.
- When preparing a new recording from a topic or draft script, set `hook_line` to the exact opening line to say first on camera.

## Output check (mechanical verification)

Save your markdown output (or the JSON handoff block as `hook.json`) and run the bundled checker so word caps, option counts, hook-type coverage, and JSON syntax are verified mechanically:

```bash
python3 scripts/check_hooks.py output.md
python3 scripts/check_hooks.py --handoff hook.json
```

Before returning your answer, confirm `check_hooks.py` prints `OK` and verify the editorial checks:

- Every candidate line listed in Step 1 is classified in Step 2.
- Rubric table is labelled `heuristic, not measured`, with any bait or unsupported hook marked `FAIL` and excluded.
- Spoken cadence is checked out loud separately from the 12-word written cap (numbers and abbreviations expand when spoken).
- One clear winner, one payoff ending citing the ending counts, and one valid JSON handoff block.

## References and worked examples

- [scripts/check_hooks.py](scripts/check_hooks.py): mechanical validator for option count, hook types, word cap, and handoff JSON.
- [references/hook-types.md](references/hook-types.md): definitions, counts, and 3 to 5 dataset examples per hook type.
- [references/rubric.md](references/rubric.md): 5-criterion scoring rubric, hard-fail rule, and hook-killer checklist (heuristic, not measured).
- [references/examples.md](references/examples.md): real <=12-word hook lines from the 81-video dataset with creator handles and URLs.
- [examples/01-software-engineering.md](examples/01-software-engineering.md): raw transcript dry run.
- [examples/02-personal-finance.md](examples/02-personal-finance.md): draft script dry run (includes a bait hard-fail).
- [examples/03-home-cooking.md](examples/03-home-cooking.md): topic brief dry run.
