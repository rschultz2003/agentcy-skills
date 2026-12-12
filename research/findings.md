# Research findings

Generated deterministically by `research/scripts/recount.py` from [`research/viral_videos.csv`](viral_videos.csv) and [`research/recount.json`](recount.json). Do not edit counts by hand; rerun `research/scripts/recount.py` after any dataset update.

For collection methodology and dataset weaknesses, see [`METHOD.md`](METHOD.md). For the paired comparison against the same creators' ordinary videos, see [`hit_vs_ordinary.md`](hit_vs_ordinary.md).

## 1. Dataset overview

- **Total viral videos:** 81 (46 Instagram, 35 X).
- **Small accounts (under 50,000 followers):** 25 videos across 23 unique creators (22 Instagram, 3 X).
- **Larger accounts (50,000 followers or more):** 56 videos across 40 unique creators.
- **Small-account reach multiple:** median 14.28x current follower count.

## 2. Core counts across the 81 viral videos

| Signal | All videos (n = 81) | Small accounts <50k (n = 25) | Notes |
| --- | --- | --- | --- |
| On-screen text in first second | 69 of 81 | 25 of 25 | Strongest pattern in small accounts |
| Captions burned in | 64 of 81 | 24 of 25 | Plain (`standard`): 43; word-by-word highlight: 21 |
| No captions (`none`) | 17 of 81 | 1 of 25 | 16 of the 17 uncaptioned videos are from accounts >=50k |
| B-roll, inserts, or overlays | 57 of 81 | 21 of 25 | 53 explicit `yes...` rows + 4 descriptive positive rows |
| Fast pace (<=2s average shot) | 6 of 81 | 2 of 25 | Slow: 44, medium: 31 (auto scene detection under-counts jump cuts) |
| Length (median, middle half) | 65s (45 to 93s) | 59s (46 to 76s) | Inclusive quartiles (`method="inclusive"`) |
| Under 60 seconds (`< 60`) | 35 of 81 | 13 of 25 | Strictly less than 60s |
| Punch-in zooms | 30 of 81 | 9 of 25 | Values starting with `"yes"` |
| Ending: punchline or emotional line | 31 of 81 | 9 of 25 | Non-exclusive substring match |
| Ending: call to action (`CTA`) | 18 of 81 | 6 of 25 | Non-exclusive substring match |
| Ending: hard cut | 17 of 81 | 6 of 25 | Non-exclusive substring match |

Ending categories are non-exclusive substring matches, not a disjoint partition: 1 video matches both punchline/emotional line and CTA, 65 of 81 match at least one of these three categories, and 16 use other endings (such as cliffhangers, key takeaway lines, or open questions).

## 3. Explicit counting rules

Every number above is recomputed by `research/scripts/recount.py` using these exact rules:

- **Small vs larger accounts:** `int(follower_count) < 50000` versus `>= 50000`.
- **First-second text:** `on_screen_text_in_first_second == "yes"` (case-insensitive).
- **Captions present:** `captions != "none"` (separating `standard` from `word-by-word highlight`).
- **B-roll or overlays present:** non-empty `b_roll_or_overlays` value that is not `"unknown"` and does not start with `"no"` (case-insensitive). In this 81-video dataset, this counts 53 `"yes..."` rows plus 4 descriptive positive rows (total 57).
- **Duration quartiles:** `statistics.quantiles(durations, n=4, method="inclusive")` for Q1, Q2, and Q3; under-60 count is strictly `duration_seconds < 60`.
- **Zooms or punch-ins:** `zooms_or_punch_ins` starts with `"yes"` (case-insensitive).
- **Endings:** case-insensitive substring matches for `"punchline"` or `"emotional"`, `"cta"`, and `"hard cut"`. Overlaps are tracked and reported above.
- **Format names:** normalized by stripping a trailing `" (new)"` suffix.

## 4. Hook types

| Hook type | All videos (n = 81) | Small accounts <50k (n = 25) |
| --- | --- | --- |
| question | 21 | 8 |
| story open | 17 | 6 |
| bold claim | 15 | 4 |
| visual surprise | 13 | 2 |
| contrarian take | 8 | 1 |
| number or result | 7 | 4 |

## 5. Formats

### Small-account format cluster

Small-account breakouts cluster in three formats: green screen over images or a website (5), street interview (4), voiceover over b-roll (4). Together those three account for 13 of 25 small-account videos.

### Formats with 5 or more videos

| Format | All (n) | Small (<50k) | Median length | Captions (word-by-word) | B-roll / overlays | Top hook type | Endings (punchline/emotional / CTA / hard cut) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Podcast or interview clip | 18 | 0 | 60s | 17 of 18 (9) | 6 of 18 | question (7) | 9 / 3 / 3 |
| Talking head | 14 | 3 | 63.5s | 10 of 14 (5) | 10 of 14 | bold claim (6) | 6 / 5 / 2 |
| Voiceover over b-roll | 10 | 4 | 75s | 6 of 10 (1) | 10 of 10 | bold claim (3) | 2 / 3 / 1 |
| Handheld vlog, selfie or POV | 7 | 2 | 83s | 5 of 7 (2) | 5 of 7 | story open (4) | 3 / 0 / 3 |
| Street interview | 6 | 4 | 76.5s | 6 of 6 (0) | 5 of 6 | question (5) | 6 / 0 / 0 |
| Green screen over images or a website | 5 | 5 | 65s | 5 of 5 (1) | 5 of 5 | visual surprise (2) | 0 / 1 / 4 |

### Formats with fewer than 5 videos (seen, too few to make rules)

- Hands-on demo with voiceover: 4 (0 small-account)
- Live stage talk or Q and A: 4 (0 small-account)
- Screen demo with voiceover: 3 (2 small-account)
- Split-screen talking head over product footage: 3 (2 small-account)
- On-location interview: 2 (1 small-account)
- Walking and talking: 2 (1 small-account)
- Fly-on-the-wall candid: 1 (0 small-account)
- Reposted clip in a quote-card frame: 1 (1 small-account)
- Scripted skit: 1 (0 small-account)

## 6. Hit versus ordinary summary

**Headline finding: no edit separated a creator's hit from their ordinary videos.** Across 17 paired small creators and 47 ordinary Instagram Reels (compared only against each creator's own hit), no observed edit consistently separated breakout hits from ordinary uploads:

- **First-second text:** 17 of 17 hits vs 20 yes, 0 no, 27 not checked in ordinary videos.
- **Captions:** 17 of 17 hits vs 37 yes, 0 no, 10 not checked in ordinary videos.
- **B-roll or overlays:** 14 of 17 hits vs 32 yes, 0 no, 15 not checked in ordinary videos.
- **Length direction:** 8 of 17 hits were longer than every control from that creator, 6 were shorter than every control, and 3 fell within the control range.

Full anonymized breakdown and coverage caveats are in [`hit_vs_ordinary.md`](hit_vs_ordinary.md).

## 7. Interpretation (not a measured causal result)

This section is an interpretation of the counts above, not a measured causal finding:

- **Baseline packaging looks like table stakes for small accounts.** Almost every small-account breakout in the dataset used first-second on-screen text, burned-in captions, and visual inserts or overlays, and where checked the paired creators used those baseline elements on their ordinary videos too.
- **Editing alone does not explain why one post breaks out.** Because no observed edit consistently separated hits from ordinary videos by the same creators, this dataset does not support any claim that an edit causes virality. The difference likely sits in the topic, premise, and opening line, which remains an unmeasured hypothesis in this dataset.
- **Weaknesses matter.** The videos were gathered by AI agents, not randomly sampled, 56 of 81 come from accounts with 50k or more followers, automatic scene detection under-counts jump cuts, music estimates are unreliable, and frame-accurate timing was not measured. Read [`METHOD.md`](METHOD.md) before drawing stronger conclusions.
