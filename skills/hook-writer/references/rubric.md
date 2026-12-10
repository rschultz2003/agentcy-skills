# Hook Scoring Rubric

**Status: heuristic, not measured. This rubric is a judgement aid for choosing an opening. Scores do not predict views.**

Use this rubric to compare candidate opening lines for the same video and pick the clearest, most honest option. Every option is scored from **1 to 5** on five criteria (maximum total: 25).

## Criteria (1 to 5 each)

### 1. Specificity
Does the line anchor the viewer in a concrete detail, name, number, object, or situation?

- **1**: Vague generality ("A quick tip about money", "Here is something interesting").
- **3**: Names the general topic or problem, but without a concrete detail, number, or example.
- **5**: Names a specific object, number, timeframe, or exact situation the viewer can picture immediately.

### 2. Curiosity gap
Does the viewer know what the video is about AND feel an open loop they want closed?

- **1**: Either gives away the whole point with no reason to keep watching, or is too cryptic to tell what the video is about.
- **3**: Topic is clear, with mild interest, but the tension or contrast is weak.
- **5**: Topic is clear on first listen and opens a sharp contrast, question, or stake that only the video resolves.

### 3. Audience relevance
Is it unmistakably aimed at a stated viewer and a real problem or interest they care about?

- **1**: Generic broadcast aimed at everyone and no one.
- **3**: Roughly fits the niche, but the viewer has to guess whether it applies to them.
- **5**: Directly signals who this is for ("you", their role, or their exact recurring problem) in plain terms.

### 4. Speakable under 3 seconds
Can a speaker say the hook naturally in under 3 seconds (12 written words or fewer) with zero delay? Assess the spoken line separately from the written word cap: numbers, dollar amounts, and abbreviations (`$14,800`, `38ms`, `EXPLAIN ANALYZE`) expand into multiple spoken words and add syllables.

- **1**: Over 15 written words, or over 3.5 seconds when read aloud because of tangled clauses, expanded numbers, jargon, or throat-clearing ("Hey guys, today I want to talk about...").
- **3**: 13 to 15 written words, or 12 words or fewer whose expanded numbers or phrasing push spoken delivery slightly past 3 seconds.
- **4**: 12 written words or fewer, smooth spoken delivery around 3 seconds (for example, contains one expanded number or technical term that adds a beat).
- **5**: 12 written words or fewer, effortless natural cadence comfortably under 3 seconds, lands the topic immediately with zero warm-up.

### 5. Payoff integrity
Can the video's actual content genuinely deliver on what the hook promises?

- **1**: Bait hook, clickbait exaggeration, or claim the video never proves or contradicts.
- **2**: Overstates the result, hides critical caveats, or makes the viewer feel tricked when the payoff arrives.
- **3**: Technically true, though the delivery feels slightly smaller than the setup.
- **4**: Honest match between promise and delivery with minor framing stretch.
- **5**: Direct, honest match; the video fully pays off the opening line and leaves the viewer satisfied.

## Hard-fail rule

**Payoff integrity of 1 or 2 = automatic FAIL, regardless of total score.**

Never recommend a bait hook or an unsupported promise. Even if a bait line scores 5 on every other criterion (21/25 or 22/25), mark its status as `FAIL (bait / unsupported payoff)` and exclude it from the recommendation.

## Choosing the winner (tie-breaker)

Among options that pass Payoff integrity (score 3 or higher):

1. Pick the highest total score out of 25.
2. On a tie, prefer higher **Payoff integrity**, then higher **Specificity**, then simpler spoken cadence (**Speakable under 3 seconds**).

## Hook-killer checklist

**Status: heuristic, not measured.** Before finalizing the 5 options, check each draft against four common failure modes:

| Killer | What it looks like | How to fix it |
|---|---|---|
| **Delay** | Starts with "Hey guys", "So today", "Here's the thing", or vague hype before naming the topic. | Cut the warm-up and start on the topic, number, or scene in word one. |
| **Confusion** | Clever wordplay, stacked technical nouns, or a riddle the viewer must decode. | Use plain everyday words in one short sentence. Read it out loud. |
| **Irrelevance** | Broad category label ("Three database tips") with no viewer or stake. | Address the specific viewer and the exact pain or goal they recognize. |
| **Flat / no contrast** | Clear and relevant, but completely predictable with no open loop. | Add a real contrast (common assumption vs reality), a specific number, or an open question the video answers. |

## Spoken-line and title craft checks

**Status: heuristic, not measured** (except where dataset counts are cited).

- **Read-aloud test**: Read every candidate hook out loud at normal speaking pace. If you would not say it to a friend across a table, rewrite it.
- **Avoid filler and stiff clichés**: Skip canned intros ("Let that sink in", "Buckle up", "In today's world", "Plot twist:") and buzzwords ("unlock", "unleash", "harness", "leverage", "delve", "next level").
- **Pair with a first-second title**: On-screen text in the first second appeared in **69 of 81 videos overall** and **25 of 25 small-account videos** in the dataset. Keep the title short enough to read on mute on frame 1 (8 words or fewer: heuristic default, not measured), reinforcing the spoken hook without repeating a full 12-word sentence verbatim when a tighter 4-to-7-word title scans faster.
