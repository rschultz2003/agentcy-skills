# Hit versus ordinary videos (paired small-creator comparison)

**Headline finding: no edit separated a creator's hit from their ordinary videos.**

Across 17 small-account creators (under 50,000 followers) and 47 of their own ordinary Instagram Reels, no observed edit consistently separated breakout hits from ordinary uploads.

## 1. Aggregate comparison (17 hits vs 47 ordinary Reels)

Each creator's hit from [`viral_videos.csv`](viral_videos.csv) is counted once and compared only against ordinary Reels from the same creator posted within 60 days either side of the hit and at or below that creator's typical view median.

| Edit | Paired hits (n = 17) | Ordinary Reels (n = 47) | Notes |
| --- | --- | --- | --- |
| On-screen text in first second | 17 yes | 20 yes, 0 no, 27 not checked | Every checked ordinary video had first-second text (27 not checked) |
| Captions | 17 yes (14 standard, 3 word-by-word) | 37 yes (32 standard, 5 word-by-word), 0 no, 10 not checked | Every checked ordinary video had captions; 2 controls used a different caption style than their paired hit |
| B-roll or overlays | 14 yes, 3 no | 32 yes, 0 no, 15 not checked | Every checked ordinary video had inserts or overlays, including 5 controls whose paired hit had none |

Important reading notes:

- **Not checked (`unknown`) is not `no`.** Ordinary videos were verified directly in the browser player without downloading media, so fields that could not be confirmed visually were left as `unknown` rather than coded as absent. Zero ordinary videos were confirmed without first-second text, captions, or overlays where checked.
- **Weighting and format match:** 33 of the 47 ordinary Reels match the paired hit's exact format; 14 use another format from the same creator. Raw ordinary totals weight creators with 3 controls more heavily than creators with 1 or 2 controls.
- **Unmeasured fields on ordinary videos:** Pace (`0 of 47`), zooms or punch-ins (`0 of 47`), endings (`0 of 47`), and all frame-accurate timing metrics (seconds to first word, cut count, median seconds between cuts, longest pause, words per minute, and title duration) were not measured on the ordinary set. Hook lines are known for 24 of 47 ordinary videos (visible titles or captions only), and hook types for 17 of 47.

## 2. Length comparison by anonymized creator (Creator A to Q)

Across all 17 paired creators, video length showed no consistent direction:

- **8 of 17 hits** were longer than every verified ordinary control from that creator.
- **6 of 17 hits** were shorter than every verified ordinary control from that creator.
- **3 of 17 hits** fell within the control length range.

Restricting to the 15 creators with at least one same-format control shows the same split: **8 of 15** hits were longer than all same-format controls, **5 of 15** were shorter than all same-format controls, and **2 of 15** fell within range.

### Why handles, URLs, and exact hit durations are omitted

Naming a small creator's lower-performing posts as "ordinary" in a public repository is unfair to them, so `ordinary_videos.csv` is kept outside this repository. Exact hit durations are also omitted from the table below because 19 of the 25 small-account hits have unique durations in [`viral_videos.csv`](viral_videos.csv), which would allow re-identifying Creator A through Q. Rows are ordered deterministically by `(ordinary_count, same_format_count, hit_length_position)` from [`recount.json`](recount.json), leaking neither CSV row order nor follower count.

| Creator | Ordinary videos | Same-format controls | Hit length vs controls |
| --- | --- | --- | --- |
| Creator A | 3 | 3 | longer than all controls |
| Creator B | 3 | 3 | longer than all controls |
| Creator C | 3 | 3 | longer than all controls |
| Creator D | 3 | 3 | longer than all controls |
| Creator E | 3 | 3 | shorter than all controls |
| Creator F | 3 | 3 | within control range |
| Creator G | 3 | 2 | longer than all controls |
| Creator H | 3 | 2 | longer than all controls |
| Creator I | 3 | 2 | longer than all controls |
| Creator J | 3 | 2 | shorter than all controls |
| Creator K | 3 | 2 | within control range |
| Creator L | 3 | 1 | shorter than all controls |
| Creator M | 3 | 1 | within control range |
| Creator N | 3 | 0 | longer than all controls |
| Creator O | 2 | 2 | shorter than all controls |
| Creator P | 2 | 0 | shorter than all controls |
| Creator Q | 1 | 1 | shorter than all controls |

## 3. Separate note on the 2-row TikTok control sample

One paired creator also had a matching cross-posted TikTok video with 2 verified ordinary TikTok controls (a third candidate returned HTTP 403 and was excluded). One TikTok control was shorter than the hit and the other was longer, showing no consistent run-time direction; other editing fields were not confirmed. Because it is a single creator on a separate platform, this 2-row sample is kept separate from the 47-video Instagram comparison set and excluded from the repository for the same privacy reason.

## 4. Interpretation (not a measured causal result)

This section is an interpretation of the paired comparison, not a measured causal proof:

- The data does not show that any edit causes virality or separates a creator's hit from their ordinary posts.
- Packaging (first-second text, burned-in captions, and visual inserts or overlays) appears to be table stakes for small accounts: where checked, paired creators were already applying first-second text and captions across both hits and ordinary videos, and overlays on 14 of 17 hits and 32 of 47 controls.
- The topic, premise, and opening line remain an unmeasured hypothesis for why one post outperforms another from the same creator.

For full dataset counts, see [`findings.md`](findings.md). For collection procedures and limitations, see [`METHOD.md`](METHOD.md).
