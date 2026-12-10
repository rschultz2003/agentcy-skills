# Dry Run 03: Home Cooking (Topic Brief)

## Input

**Input type**: Topic brief (no transcript or draft script yet).

> **Topic**: How to pan-sear boneless, skinless chicken breast at home without drying it out.
> **Core steps to cover**: Pound the thick end so the whole breast is an even 3/4 inch thick (preventing the thin half from overcooking while the thick half catches up), pat the surface dry with paper towels, sear undisturbed in a medium-high pan with a thin film of oil, verify 165 F (74 C) in the thickest part with an instant-read thermometer, and rest for 5 minutes before slicing.

---

## Step 1: Core payoff and audience

Because the input is a topic brief rather than a transcript, there are no pre-existing spoken lines to extract.

- **Intended audience**: Home cooks who make weeknight chicken breast and are tired of chalky, overcooked meat.
- **Core payoff**: Two concrete fixes (pounding to an even 3/4 inch so the whole piece finishes together, plus checking 165 F with an instant-read thermometer instead of guessing by time) that produce browned, juicy, safely cooked pan-seared chicken breast.

---

## Step 2: Map topic angles to the 6 observed hook types

Using `references/hook-types.md` (81 videos overall; 25 small accounts):

- **Bold claim** (15 of 81 / 4 of 25 small): Call out that the mistake ruining pan-seared chicken happens before the pan even heats (uneven thickness).
- **Question** (21 of 81 / 8 of 25 small): Ask directly why home-cooked chicken breast turns dry and chalky.
- **Contrarian take** (8 of 81 / 1 of 25 small): Challenge cooking chicken breast by a kitchen timer instead of even thickness and a 165 F thermometer check.
- **Number or result** (7 of 81 / 4 of 25 small): Lead with the exact even thickness (three-quarter inch) and thermometer target (165 F).
- **Visual surprise** (13 of 81 / 2 of 25 small): Open on frame 1 slicing an uneven breast next to an evenly pounded breast (viable only if filming both; note visual surprise skewed 11 of 13 to large accounts).

---

## Step 3: Five options across 5 hook types (<= 12 words each)

First-second on-screen text appeared in 69 of 81 videos overall and 25 of 25 small-account videos. Every option below pairs a spoken line of 12 words or fewer with a matching first-second on-screen title.

1. **Bold claim** *(11 words)*
   - **Spoken hook**: "The biggest mistake with chicken breast happens before the pan heats."
   - **First-second title**: `The mistake before the pan heats`
2. **Question** *(10 words)*
   - **Spoken hook**: "Why does your pan-seared chicken breast always turn out dry?"
   - **First-second title**: `Why your chicken breast dries out`
3. **Contrarian take** *(11 words)*
   - **Spoken hook**: "Stop timing chicken breast by minutes when one half is double."
   - **First-second title**: `Stop cooking chicken breast by timer`
4. **Number or result** *(11 words)*
   - **Spoken hook**: "Pound chicken evenly and pull at 165 on an instant thermometer."
   - **First-second title**: `Even thickness + 165F thermometer check`
5. **Visual surprise** *(11 words; requires side-by-side slice shot on frame 1)*
   - **Spoken hook**: "Same pan, same heat, one chicken breast pounded flat, one left thick."
   - **First-second title**: `Pounded flat vs uneven chicken breast`

---

## Step 4: Rubric scoring and recommendation

*Status: heuristic, not measured. This rubric is a judgement aid for choosing an opening. Scores do not predict views.*

| Option | Type | Words | Specificity | Curiosity gap | Audience relevance | Speakable (<3s) | Payoff integrity | Total (/25) | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1. "The biggest mistake with chicken breast happens before the pan heats." | Bold claim | 11 | 4 | 5 | 5 | 5 | 5 | 24 | PASS |
| 2. "Why does your pan-seared chicken breast always turn out dry?" | Question | 10 | 4 | 4 | 5 | 5 | 5 | 23 | PASS |
| 3. "Stop timing chicken breast by minutes when one half is double." | Contrarian take | 11 | 4 | 4 | 5 | 4 | 5 | 22 | PASS |
| 4. "Pound chicken evenly and pull at 165 on an instant thermometer." | Number or result | 11 | 5 | 3 | 5 | 4 | 5 | 22 | PASS |
| 5. "Same pan, same heat, one chicken breast pounded flat, one left thick." | Visual surprise | 11 | 5 | 5 | 4 | 4 | 5 | 23 | PASS |

Note on spoken pacing: Options 3, 4, and 5 score 4 on `Speakable (<3s)` because `165` expands to three spoken words ("one sixty five") and the paired clauses in Options 3 and 5 need an extra breath.

**Recommendation: Option 1 ("The biggest mistake with chicken breast happens before the pan heats.")**

Option 1 wins because it names the exact food and problem immediately, creates a clear curiosity gap about what happens before the stove is even on, and delivers honestly on that promise by showing how pounding the thick end to an even 3/4 inch lets the entire breast hit a thermometer-confirmed 165 F at the same time without drying out the thin half. Unlike Option 5, it does not require cooking a second breast for a split comparison shot on frame 1.

---

## Step 5: Payoff ending

Endings in the 81-video dataset leaned toward a punchline or emotional line (31 of 81) over a call to action (18 of 81) or a hard cut (17 of 81).

- **Suggested closing line**: "Even thickness hits 165 together on the thermometer, so you stop drowning dry chicken in sauce."
- **Why it pays off the hook**: It directly ties the pre-pan fix from sentence one to a safe, thermometer-verified 165 F finish and lands on a relatable weeknight punchline.

---

## Handoff to reel-editor

Save as `hook.json` and pass to `plan_edit.py --hook-json hook.json`:

```json
{
  "hook_line": "The biggest mistake with chicken breast happens before the pan heats.",
  "title_text": "The mistake before the pan heats",
  "hook_type": "bold claim",
  "ending_note": "Close on the punchline: Even thickness hits 165 together on the thermometer, so you stop drowning dry chicken in sauce."
}
```
