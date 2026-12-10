# Dry Run 03: Home Cooking (Topic Brief)

## Input

**Input type**: Topic brief (no transcript or draft script yet).

> **Topic**: How to pan-sear boneless, skinless chicken breast at home without drying it out.
> **Core steps to cover**: Pound the thick end so the whole breast is an even 3/4 inch thick, pat the surface dry with paper towels, sear undisturbed in a medium-high pan with a thin film of oil, then pull it off the heat at 155 F (68 C) and rest for 5 minutes so carryover heat brings it safely to 165 F (74 C).

---

## Step 1: Core payoff and audience

Because the input is a topic brief rather than a transcript, there are no pre-existing spoken lines to extract.

- **Intended audience**: Home cooks who make weeknight chicken breast and are tired of chalky, overcooked meat.
- **Core payoff**: Two concrete fixes (even thickness + pulling at 155 F and resting to 165 F) that produce browned, juicy pan-seared chicken breast on a normal stove.

---

## Step 2: Map topic angles to the 6 observed hook types

Using `references/hook-types.md` (81 videos overall; 25 small accounts):

- **Question** (21 of 81 / 8 of 25 small): Ask directly why home-cooked chicken breast turns dry and chalky.
- **Contrarian take** (8 of 81 / 1 of 25 small): Challenge the standard habit of cooking chicken in the pan all the way to 165 F.
- **Number or result** (7 of 81 / 4 of 25 small): Lead with the exact pull temperature (155 F) and 5-minute rest.
- **Visual surprise** (13 of 81 / 2 of 25 small): Open on frame 1 slicing side-by-side dry vs juicy chicken breasts (viable only if filming that split shot on frame 1; note visual surprise skewed 11 of 13 to large accounts).
- **Bold claim** (15 of 81 / 4 of 25 small): Call out the single biggest mistake ruining pan-seared chicken breast.

---

## Step 3: Five options across 5 hook types (<= 12 words each)

First-second on-screen text appeared in 69 of 81 videos overall and 25 of 25 small-account videos. Every option below pairs a spoken line of 12 words or fewer with a matching first-second on-screen title.

1. **Contrarian take** *(10 words)*
   - **Spoken hook**: "Stop cooking chicken breast to 165 degrees in the pan."
   - **First-second title**: `Pull chicken at 155F, not 165F`
2. **Question** *(10 words)*
   - **Spoken hook**: "Why does your pan-seared chicken breast always turn out dry?"
   - **First-second title**: `Why your chicken breast dries out`
3. **Number or result** *(11 words)*
   - **Spoken hook**: "Pull chicken at 155 degrees and let five minutes finish it."
   - **First-second title**: `The 155F + 5-minute chicken rule`
4. **Bold claim** *(11 words)*
   - **Spoken hook**: "The biggest mistake with chicken breast happens before the pan heats."
   - **First-second title**: `The mistake before the pan heats`
5. **Visual surprise** *(11 words; requires side-by-side slice shot on frame 1)*
   - **Spoken hook**: "Same pan, same chicken breast, ten degrees apart in the skillet."
   - **First-second title**: `155F pull vs 165F pull`

---

## Step 4: Rubric scoring and recommendation

*Status: heuristic, not measured. This rubric is a judgement aid for choosing an opening. Scores do not predict views.*

| Option | Type | Words | Specificity | Curiosity gap | Audience relevance | Speakable (<3s) | Payoff integrity | Total (/25) | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1. "Stop cooking chicken breast to 165 degrees in the pan." | Contrarian take | 10 | 5 | 5 | 5 | 5 | 5 | 25 | PASS |
| 2. "Why does your pan-seared chicken breast always turn out dry?" | Question | 10 | 4 | 4 | 5 | 5 | 5 | 23 | PASS |
| 3. "Pull chicken at 155 degrees and let five minutes finish it." | Number or result | 11 | 5 | 4 | 4 | 5 | 5 | 23 | PASS |
| 4. "The biggest mistake with chicken breast happens before the pan heats." | Bold claim | 11 | 4 | 5 | 5 | 5 | 5 | 24 | PASS |
| 5. "Same pan, same chicken breast, ten degrees apart in the skillet." | Visual surprise | 11 | 5 | 5 | 4 | 5 | 5 | 24 | PASS |

**Recommendation: Option 1 ("Stop cooking chicken breast to 165 degrees in the pan.")**

Option 1 wins because it directly challenges the safety number every home cook knows (`165 degrees`), immediately opens a loop ("isn't 165 required for food safety?"), and pays that loop off honestly by showing carryover heat during the 5-minute rest reaching a safe 165 F without drying out the meat. Unlike Option 5, it does not require cooking a second comparison breast for a split shot on frame 1.

---

## Step 5: Payoff ending

Endings in the 81-video dataset leaned toward a punchline or emotional line (31 of 81) over a call to action (18 of 81) or a hard cut (17 of 81).

- **Suggested closing line**: "Five minutes on the board hits 165 safely, and you never have to drown dry chicken in sauce again."
- **Why it pays off the hook**: It directly resolves the food-safety tension opened in sentence one while landing on a relatable kitchen punchline.

---

## Handoff to reel-editor

Save as `hook.json` and pass to `plan_edit.py --hook-json hook.json`:

```json
{
  "hook_line": "Stop cooking chicken breast to 165 degrees in the pan.",
  "title_text": "Pull chicken at 155F, not 165F",
  "hook_type": "contrarian take",
  "ending_note": "Close on the punchline: Five minutes on the board hits 165 safely, and you never have to drown dry chicken in sauce again."
}
```
