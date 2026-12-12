# The research behind the defaults

The two skills in this repository have defaults: a title on the first frame, captions burned in, pictures over the speaker, no forced fast cutting. Those defaults come from a small study. This folder holds all of it: the data, the method, the code that counts, and the weaknesses.

Read this before repeating any number from it.

## What was studied

81 short talking videos that were widely shared on Instagram and X, 25 of them from accounts with fewer than 50,000 followers. Then, for 17 of those small creators, their most shared video was compared with 47 of their own ordinary videos.

## The main finding

No edit separated a creator's most shared video from their ordinary ones.

<!-- BEGIN:RECOUNT_HIT_VS_ORDINARY_TABLE -->
| Edit | Hits (17) | Ordinary (47) |
| --- | --- | --- |
| Text in first second | 17 | 20 yes, 0 no, 27 not checked |
| Captions | 17 | 37 yes, 0 no, 10 not checked |
| B-roll or overlays | 14 | 32 yes, 0 no, 15 not checked |
<!-- END:RECOUNT_HIT_VS_ORDINARY_TABLE -->

Where it could be checked, the ordinary videos had the same title, captions and overlays as the widely shared one. Length pointed in no direction either: 8 of the 17 widely shared videos were longer than every ordinary video from the same creator, 6 were shorter than every one, and 3 fell in between.

So these edits are a baseline that small-account videos share, not a reason one of them spreads. The skills get a video to that baseline quickly. Nothing here shows that an edit makes a video more likely to be shared, and the idea that the topic and the opening line make the difference is an interpretation, not something this study measured.

## The counts

<!-- BEGIN:RECOUNT_SUMMARY_STATS -->
- **Dataset size:** 81 viral videos (46 Instagram, 35 X), including 25 from accounts under 50k followers.
- **On-screen text in first second:** 69 of 81 (25 of 25 small accounts).
- **Captions burned in:** 64 of 81 (24 of 25 small accounts; 43 plain vs 21 word-by-word highlight).
- **B-roll, inserts, or overlays:** 57 of 81 (21 of 25 small accounts).
- **Length:** median 65s (middle half 45 to 93s); small accounts median 59s (46 to 76s).
<!-- END:RECOUNT_SUMMARY_STATS -->

Every number above is recomputed from `viral_videos.csv` by `scripts/recount.py`, and a test fails if this page, `findings.md` or `recount.json` drifts from the data.

## Weaknesses

The short version. `METHOD.md` has the full list.

- **Collected and labelled by AI agents, not sampled.** The videos were found by AI agents working from a written brief, through listing sites and search. Nobody drew a random sample, and no person watched and coded each video.
- **Weighted to large accounts.** 56 of the 81 videos come from accounts with 50,000 or more followers, where an existing audience does much of the work.
- **"Widely shared" has a loose floor.** Videos qualified on raw reach or on reach relative to the account's size, so 9 of the 81 have under 100,000 views.
- **"Small account" means small on that platform.** Follower counts are for the platform the video was posted on. One creator behind 3 of the 25 small-account videos has a much larger audience elsewhere, and 2 more belong to sister accounts of a show with 684,389 followers. Five of the 25 are therefore not independent small creators.
- **Labels are rough.** Opening-line types and formats were assigned by AI and some are debatable. Pace comes from automatic scene detection, which misses jump cuts. Music was guessed from loudness and is not used for anything.
- **Opening lines are trimmed to 12 words.** 30 of the 78 recorded lines sit at exactly that length, so they say nothing about how long an opening should be.
- **The comparison is partly blind.** Of the 47 ordinary videos, 27 were not checked for first-second text, 10 for captions and 15 for overlays.
- **Nothing was timed.** Pause lengths, time to first word, cut counts and speaking rate were not measured for any video.

## Files

| File | What it is |
|---|---|
| [`viral_videos.csv`](viral_videos.csv) | The 81 videos: link, account size, views, length and the coded fields |
| [`findings.md`](findings.md) | Every count, generated from the CSV |
| [`hit_vs_ordinary.md`](hit_vs_ordinary.md) | The 17-creator comparison, with creators anonymised |
| [`METHOD.md`](METHOD.md) | How the data was collected and coded, and every known weakness |
| [`recount.json`](recount.json) | The same counts in machine-readable form |
| [`scripts/recount.py`](scripts/recount.py) | The code that produces all of the above |

The rows for the ordinary videos are not published. Labelling a named small creator's lower-performing videos as "ordinary" in public would be unfair to them, so only totals and an anonymised summary are here.

## If you are in the data

`viral_videos.csv` lists public posts with public counts. To have a row removed, open an issue with the link or the handle, or email `reuben@theagentcy.io`. It will be removed and the counts regenerated.
