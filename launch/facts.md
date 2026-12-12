# Launch facts reference

Plain factual reference for `rschultz2003/agentcy-skills`. Every count below matches [`research/recount.json`](../research/recount.json) and [`research/findings.md`](../research/findings.md) (81 viral videos: 46 Instagram, 35 X; 25 videos from 23 unique small accounts under 50k followers; 56 videos from 40 unique accounts with 50k+ followers; paired comparison of 17 small creators against 47 of their own ordinary Instagram Reels).

## Ten strongest findings

1. **First-second on-screen text was universal in small-account breakouts:** 25 of 25 videos from accounts under 50k followers had on-screen text in the first second, and 69 of 81 videos had it overall.
2. **Burned-in captions appeared in nearly every small-account breakout:** 24 of 25 small-account videos and 64 of 81 videos overall had burned-in captions; 16 of the 17 uncaptioned videos came from accounts with 50k+ followers (only 1 of 25 small-account videos had no captions).
3. **Plain captions outnumbered word-by-word highlight 2 to 1:** Among the 64 captioned videos, 43 used plain (`standard`) captions versus 21 using word-by-word highlight (among the 24 captioned small-account videos, 16 used plain captions versus 8 word-by-word highlight).
4. **Most viral videos gave viewers something else to look at:** 57 of 81 videos overall (53 explicit `yes...` rows plus 4 descriptive positive rows) and 21 of 25 small-account videos used b-roll, inserts, or overlays.
5. **Fast cutting was rare in automatic scene detection:** Only 6 of 81 videos overall (and 2 of 25 small-account videos) registered fast pace (`<= 2s` average shot), versus 44 slow and 31 medium (note: automatic scene detection under-counts same-frame jump cuts).
6. **Viral clips ran closer to a minute than 30 seconds:** Median duration across all 81 videos was 65s (middle half 45 to 93s, inclusive quartiles), and only 35 of 81 were strictly under 60 seconds; small-account breakouts had a median length of 59s (middle half 46 to 76s, with 13 of 25 under 60s).
7. **No observed edit separated a creator's hit from their ordinary videos:** Across 17 paired small creators and 47 of their own ordinary Instagram Reels, checked ordinary uploads used the same baseline packaging as hits: first-second text (17 of 17 hits vs 20 yes, 0 no, 27 not checked ordinary), captions (17 of 17 hits vs 37 yes, 0 no, 10 not checked ordinary), and b-roll or overlays (14 of 17 hits vs 32 yes, 0 no, 15 not checked ordinary).
8. **Video length showed no consistent direction against each creator's ordinary uploads:** Across the 17 paired creators, 8 of 17 hits were longer than every verified ordinary control from that creator, 6 of 17 were shorter than every control, and 3 of 17 fell within the control range (same split across the 15 creators with same-format controls: 8 longer, 5 shorter, 2 within range).
9. **Small-account breakouts clustered in three visual formats:** 13 of 25 small-account videos fell into just three formats: green screen over images or a website (5), street interview (4), and voiceover over b-roll (4). Podcast or interview clips were the largest format overall (18 of 81), but 0 of 25 small-account breakouts were podcast clips.
10. **Endings leaned toward payoff lines over calls to action:** Across all 81 videos, endings matched punchline or emotional line in 31 videos, call to action in 18, and hard cut in 17, with 1 video matching both punchline/emotional line and CTA (65 of 81 matched at least one of those three; 16 used other endings). Across opening hook types (all 81 / small accounts 25): question (21 / 8), story open (17 / 6), bold claim (15 / 4), visual surprise (13 / 2), contrarian take (8 / 1), and number or result (7 / 4).

## Three weaknesses most likely to be raised by critics (and honest answers)

### 1. Selection bias and survivor bias (gathered by AI agents, weighted to large accounts)

- **Criticism:** The 81 videos were gathered and labelled by AI agents from public listing sites, search results, and API queries rather than randomly sampled or coded by a person, and 56 of 81 come from accounts with 50k+ followers where existing audience size and name recognition are possible confounders that the study did not measure. 9 of the 81 have under 100,000 views, and 5 of the 25 small-account rows are not independent small creators (3 belong to one creator with a much larger audience on other platforms, 2 to sister accounts of a show with 684,389 followers).
- **Honest answer:** That limitation is real and stated up front in `research/README.md` and `research/METHOD.md`. It is why every core count is broken out separately for the 25 small-account (<50k) breakouts, why the study added a paired within-creator comparison against 47 of those same small creators' ordinary Reels, and why the repository describes only what these 81 viral videos have in common rather than claiming a representative sample of all short-form video.

### 2. Incomplete ordinary-video coverage and unmeasured frame-accurate timing

- **Criticism:** Ordinary controls were inspected directly in the browser player without downloading media, leaving 27 first-second text fields, 10 caption fields, and 15 overlay fields marked `not checked`, with hook lines known for only 24 of 47 (visible text only) and hook types for 17 of 47. Six of the 23 small creators have no ordinary controls (including the only small X account), automatic scene detection under-counts jump cuts, music loudness coding is unreliable (22 of 81 unknown), caption word counts came from 8-frame contact sheets, and zero frame-accurate timing metrics (time to first word, cut count, pause lengths, words per minute, title duration) were measured.
- **Honest answer:** All of those gaps are documented plainly in `research/METHOD.md` and `research/hit_vs_ordinary.md`. `not checked` is reported openly and never treated as `no`; zero ordinary controls were confirmed absent where checked. Unreliable fields like music produced no editing rule, and every unmeasured default in `reel-editor` (such as the pause lengths and the number of words in a caption) is listed under "Not measured at all" in `skills/reel-editor/references/evidence.md`.

### 3. No causal proof that hooks or ideas drive virality

- **Criticism:** Showing that baseline edits look the same across hits and ordinary uploads does not prove that the opening hook or core idea drove the breakout, and nothing in `hook-writer` has been validated against view counts.
- **Honest answer:** Correct. Across the 17 paired creators and 47 ordinary controls, no observed edit separated a creator's hit from their ordinary videos (with 27 of 47 controls unchecked on first-second text, 10 unchecked on captions, and 15 unchecked on overlays). That suggests baseline editing is table stakes for small accounts rather than a measured differentiator in this sample, while pointing to the topic, premise, and opening line is explicitly labelled an unmeasured interpretation rather than a measured causal result. `hook-writer` no longer scores openings with numbers: it picks one by judgement, says why, and names a runner-up to test. `reel-editor`'s check measures the finished file (size, framing, title, captions, pauses, loudness) and says nothing about views.

## What the tools do (version 2, December 2026)

Facts about the two skills, each checked against the code or against [`proof/README.md`](../proof/README.md).

- **One command.** `reel.py render CLIP` cuts, frames, titles, captions, levels the sound and checks the result. Version 1 took eleven scripts.
- **Local and free.** Nothing is uploaded, no API key is needed, and the only download is a speech model of about 460 MB, once.
- **It finds the speaker.** A bundled face detector crops a wide shot around the person wherever they stand. In testing, a speaker 70% of the way across the frame stayed in frame in 6 of 6 sampled frames. Version 1 cropped that speaker out.
- **Steady room noise does not hide the pauses.** 18.5 seconds removed from a test clip with steady background noise, against 18.1 from the same speech in silence. Version 1 removed 0.74 seconds from the noisy one. Music and traffic were not tested.
- **Captions stay timed to the speech after cuts.** With one line moved to the front and two dropped, 64 of 66 caption words were heard within a second of their caption: typical offset 0.01 seconds, nine in ten within 0.04, largest 0.12 (measured with the same speech model, on computer-generated speech).
- **Captions never run across the end of a sentence.** 0 of 29 in the test edit. Version 1 had 9 of 27.
- **It checks its own work.** Every render ends with a report measured from the finished file, and `--listen` transcribes the result to confirm the captions match what is heard.
- **Three looks** with open-licence fonts bundled, so output is the same on every machine.
- **Memory stays flat on long clips.** A 4 minute 36 second clip with 73 cuts rendered with ffmpeg at 420 MB.
- **It was reviewed before release.** An independent reviewer was asked to break it, and a second agent then checked the fixes. Between them they found more than twenty faults, listed with their fixes in `proof/README.md`.
- **`hook-writer` needs no tools.** It returns ten openings with on-screen titles from a topic, a draft or a transcript, and marks which lines are already in the recording.
- **Tests.** 95 unit tests and 20 end-to-end tests, run by hand before each merge, with no recorded media in the repository.

Limits to state alongside any of the above: tested on Linux with generated clips and computer-generated speech. Not yet run on real footage of real people, on real voices, on macOS or Windows, on real HDR recordings, or in languages other than English. An um the speech model does not hear is not removed.
