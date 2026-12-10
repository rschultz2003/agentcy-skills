# Dry Run 02: Personal Finance (Draft Script)

## Input

**Input type**: Draft script about building a freelance tax reserve so quarterly estimated taxes never cause a cash crunch.

**Stated audience**: First- and second-year freelancers and independent contractors in the US.

> **Current draft opening**: "Hey everyone, today I want to share a quick personal finance tip for freelancers about saving for taxes so you don't get stressed out in April."
>
> **Draft body**: "My first year freelancing, I billed $62,000, spent what was in my checking account, and got hit with a $14,800 tax bill I didn't have in cash. Nobody withholds taxes from a client invoice for you. Now I follow one boring rule on the exact day a client pays: I move 30 percent straight into a separate savings account labelled Taxes and I never touch it. When quarterly estimated taxes come due every April, June, September, and January, the money is already sitting there earning interest. You don't owe less tax, you just stop paying it out of panic."

---

## Step 1: Candidate openings from the draft script

1. Current opening: "Hey everyone, today I want to share a quick personal finance tip for freelancers" (starts with filler and a broad category label)
2. Body line 1: "My first year freelancing, I got hit with a $14,800 tax bill I didn't have in cash." (concrete stake and dollar figure)
3. Body line 2: "Nobody withholds taxes from a client invoice for you." (clear audience truth)
4. Body line 3: "On the day a client pays, I move 30 percent into a separate Taxes account." (specific action and percentage)
5. Body line 4: "You don't owe less tax, you just stop paying it out of panic." (honest constraint and closing punchline)

---

## Step 2: Classify candidates into the 6 observed hook types

Using `references/hook-types.md` (81 videos overall; 25 small accounts):

| Candidate | Observed type | Dataset count (all / small) | Notes |
|---|---|---|---|
| Current opening ("Hey everyone, today I want to share...") | Bold claim (weak) | 15 of 81 / 4 of 25 | Generic intro; triggers delay and irrelevance hook killers |
| Body line 1 ("My first year freelancing, I got hit with a $14,800 tax bill...") | Story open | 17 of 81 / 6 of 25 | Strong emotional stake and exact dollar amount |
| Body line 2 ("Nobody withholds taxes from a client invoice...") | Contrarian take | 8 of 81 / 1 of 25 | Simple framing for W-2 workers turning freelance |
| Body line 3 ("Move 30 percent into a separate Taxes account") | Number or result | 7 of 81 / 4 of 25 | Clear 30% rule with immediate utility |
| Body line 4 ("You don't owe less tax, you just stop paying it out of panic.") | Contrarian take | 8 of 81 / 1 of 25 | Honest constraint; stronger as a closing payoff line than an opening |

---

## Step 3: Five options across 5 hook types (<= 12 words each)

First-second on-screen text appeared in 69 of 81 videos overall and 25 of 25 small-account videos. Every option below pairs a spoken line of 12 words or fewer with a matching first-second on-screen title. Option 5 is included as a common bait framing to test the hard-fail rule.

1. **Story open** *(11 words)*
   - **Spoken hook**: "My first year freelancing ended with a $14,800 surprise tax bill."
   - **First-second title**: `My $14,800 freelance tax mistake`
2. **Question** *(11 words)*
   - **Spoken hook**: "How much of every freelance invoice should go straight to taxes?"
   - **First-second title**: `How much to save from each invoice`
3. **Number or result** *(11 words)*
   - **Spoken hook**: "Move 30 percent of every client payment before you spend anything."
   - **First-second title**: `The 30% freelance tax bucket rule`
4. **Contrarian take** *(11 words)*
   - **Spoken hook**: "That money in your freelance checking account is not all yours."
   - **First-second title**: `30% of that invoice isn't yours`
5. **Bold claim (bait test)** *(10 words)*
   - **Spoken hook**: "This one tax loophole wipes out your freelance tax bill."
   - **First-second title**: `How to wipe out freelance taxes`

---

## Step 4: Rubric scoring and recommendation

*Status: heuristic, not measured. This rubric is a judgement aid for choosing an opening. Scores do not predict views.*

| Option | Type | Words | Specificity | Curiosity gap | Audience relevance | Speakable (<3s) | Payoff integrity | Total (/25) | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1. "My first year freelancing ended with a $14,800 surprise tax bill." | Story open | 11 | 5 | 5 | 5 | 4 | 5 | 24 | PASS |
| 2. "How much of every freelance invoice should go straight to taxes?" | Question | 11 | 4 | 5 | 5 | 5 | 5 | 24 | PASS |
| 3. "Move 30 percent of every client payment before you spend anything." | Number or result | 11 | 5 | 3 | 5 | 5 | 5 | 23 | PASS |
| 4. "That money in your freelance checking account is not all yours." | Contrarian take | 11 | 4 | 4 | 5 | 5 | 5 | 23 | PASS |
| 5. "This one tax loophole wipes out your freelance tax bill." | Bold claim | 10 | 3 | 5 | 5 | 5 | 1 | 19 | FAIL (bait / unsupported payoff) |

Option 1 scores 4 on `Speakable (<3s)` because `$14,800` expands to "fourteen thousand eight hundred dollar" when spoken aloud, tying Option 2 at 24/25; under the tie-breaker in `references/rubric.md`, both tie on Payoff integrity (5), and Option 1 wins on Specificity (5 vs 4). Option 5 automatically fails because the script explicitly does not reduce anyone's tax bill; it teaches cash-flow setting aside, not a tax loophole. Under the hard-fail rule, bait hooks are rejected regardless of score.

**Recommendation: Option 1 ("My first year freelancing ended with a $14,800 surprise tax bill.")**

Option 1 beats the other passing options because it names the exact audience (`first year freelancing`), anchors on a real dollar amount (`$14,800`), and leaves the viewer wanting to know what went wrong and what rule prevented it the next year. Unlike Option 3, it does not give away the 30 percent rule before the viewer has a reason to care.

---

## Step 5: Payoff ending

Endings in the 81-video dataset leaned toward a punchline or emotional line (31 of 81) over a call to action (18 of 81) or a hard cut (17 of 81).

- **Suggested closing line**: "You still owe the exact same tax, you just stop paying it out of panic."
- **Why it pays off the hook**: It contrasts the calm quarterly payment directly against the opening `$14,800` surprise, ending on a memorable, honest takeaway rather than an awkward follow plea.

---

## Handoff to reel-editor

Save as `hook.json` and pass to `plan_edit.py --hook-json hook.json`:

```json
{
  "hook_line": "My first year freelancing ended with a $14,800 surprise tax bill.",
  "title_text": "My $14,800 freelance tax mistake",
  "hook_type": "story open",
  "ending_note": "Close on the punchline: You still owe the exact same tax, you just stop paying it out of panic."
}
```
