# Dry Run 01: Software Engineering (Raw Transcript)

## Input

**Input type**: Raw transcript from a solo developer talking to camera about fixing a slow production database query.

**Stated audience**: Solo developers and backend engineers running small web apps on Postgres.

> "Hey guys, uh, so this week I almost upgraded our database server because the checkout history page was taking over four seconds to load and customers were complaining. I kept assuming we had outgrown our tiny two-gigabyte Postgres instance. Before I spent another eighty dollars a month, I finally ran EXPLAIN ANALYZE on the query that fetches recent orders. Turns out Postgres was scanning all 1.8 million rows on every single page load because we had an index on customer_id, and another index on created_at, but not one composite index on both columns together. I shipped a two-line migration with a composite index on customer_id and created_at. One missing index cut our API from four seconds to 38ms. Same cheap server, zero new hardware, and I kept my eighty dollars a month."

---

## Step 1: Candidate opening lines from the transcript

1. "Hey guys, uh, so this week I almost upgraded our database server" (current opening; starts with throat-clearing filler)
2. "The checkout history page was taking over four seconds to load" (buried in sentence 1)
3. "I kept assuming we had outgrown our tiny two-gigabyte Postgres instance." (sentence 2)
4. "Postgres was scanning all 1.8 million rows on every single page load" (buried in sentence 4)
5. "One missing index cut our API from four seconds to 38ms." (buried in sentence 6; verbatim 11-word spoken line ready to move to the front)
6. "Same cheap server, zero new hardware, and I kept my eighty dollars a month." (closing beat)

---

## Step 2: Classify candidates into the 6 observed hook types

Using `references/hook-types.md` (81 videos overall; 25 small accounts):

| Candidate | Observed type | Dataset count (all / small) | Notes |
|---|---|---|---|
| Candidate 1 ("Hey guys, uh, so this week...") | Story open | 17 of 81 / 6 of 25 | Weakened by filler delay at word one |
| Candidate 2 ("The checkout history page was taking...") | Story open | 17 of 81 / 6 of 25 | Concrete problem, misses the payoff tension |
| Candidate 3 ("I kept assuming we had outgrown...") | Contrarian take | 8 of 81 / 1 of 25 | Good setup for challenging "just upgrade the server" |
| Candidate 4 ("Postgres was scanning all 1.8 million rows...") | Number or result | 7 of 81 / 4 of 25 | Specific number, slightly technical before context |
| Candidate 5 ("One missing index cut our API from four seconds to 38ms.") | Number or result | 7 of 81 / 4 of 25 | Concrete before/after result; already in the transcript |
| Candidate 6 ("Same cheap server, zero new hardware...") | Bold claim | 15 of 81 / 4 of 25 | Better as a closing punchline than an opening |

---

## Step 3: Five options across 5 hook types (<= 12 words each)

First-second on-screen text appeared in 69 of 81 videos overall and 25 of 25 small-account videos. Every option below pairs a spoken line of 12 words or fewer with a matching first-second on-screen title.

1. **Number or result** *(verbatim transcript line for hook move, 11 words)*
   - **Spoken hook**: "One missing index cut our API from four seconds to 38ms."
   - **First-second title**: `4s to 38ms with one Postgres index`
2. **Contrarian take** *(10 words)*
   - **Spoken hook**: "Stop upgrading your database server before you run EXPLAIN ANALYZE."
   - **First-second title**: `Don't upgrade Postgres before checking this`
3. **Question** *(11 words)*
   - **Spoken hook**: "Why did our checkout page scan 1.8 million rows every load?"
   - **First-second title**: `Why one query scanned 1.8M rows`
4. **Story open** *(10 words)*
   - **Spoken hook**: "I almost spent eighty dollars monthly to fix one index."
   - **First-second title**: `Almost paid $80/mo for a missing index`
5. **Bold claim** *(10 words)*
   - **Spoken hook**: "Two separate column indexes can still make your query crawl."
   - **First-second title**: `Two indexes, still a full table scan`

---

## Step 4: Rubric scoring and recommendation

*Status: heuristic, not measured. This rubric is a judgement aid for choosing an opening. Scores do not predict views.*

| Option | Type | Words | Specificity | Curiosity gap | Audience relevance | Speakable (<3s) | Payoff integrity | Total (/25) | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1. "One missing index cut our API from four seconds to 38ms." | Number or result | 11 | 5 | 5 | 5 | 4 | 5 | 24 | PASS |
| 2. "Stop upgrading your database server before you run EXPLAIN ANALYZE." | Contrarian take | 10 | 4 | 4 | 5 | 4 | 5 | 22 | PASS |
| 3. "Why did our checkout page scan 1.8 million rows every load?" | Question | 11 | 5 | 5 | 4 | 4 | 5 | 23 | PASS |
| 4. "I almost spent eighty dollars monthly to fix one index." | Story open | 10 | 4 | 4 | 4 | 4 | 5 | 21 | PASS |
| 5. "Two separate column indexes can still make your query crawl." | Bold claim | 10 | 4 | 4 | 5 | 5 | 5 | 23 | PASS |

Note on spoken pacing: Options 1, 2, and 3 score 4 rather than 5 on `Speakable (<3s)` because `38ms`, `EXPLAIN ANALYZE`, and `1.8 million` expand into extra spoken syllables when read aloud, though all stay near or under 3 seconds.

**Recommendation: Option 1 ("One missing index cut our API from four seconds to 38ms.")**

Option 1 wins because it leads with a concrete before-and-after number (`four seconds to 38ms`), names the exact audience problem (`API` and `index`), and creates an immediate curiosity gap about which index was missing and why. It also appears verbatim in the raw transcript, so `reel-editor` can move that exact segment to the front without re-recording.

---

## Step 5: Payoff ending

Endings in the 81-video dataset leaned toward a punchline or emotional line (31 of 81) over a call to action (18 of 81) or a hard cut (17 of 81).

- **Suggested closing line**: "Same two-gigabyte server, 38 milliseconds, and I kept my eighty dollars a month."
- **Why it pays off the hook**: It closes the opening loop (the speed jump from one index) with a clean punchline contrasting the tiny two-line fix against the server upgrade that was never needed.

---

## Handoff to reel-editor

Save as `hook.json` and pass to `plan_edit.py --hook-json hook.json`:

```json
{
  "hook_line": "One missing index cut our API from four seconds to 38ms.",
  "title_text": "4s to 38ms with one Postgres index",
  "hook_type": "number or result",
  "ending_note": "Close on the punchline: Same two-gigabyte server, 38 milliseconds, and I kept my eighty dollars a month."
}
```
