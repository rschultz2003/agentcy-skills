# Research methodology

This document describes how the `agentcy-skills` short-form video dataset and paired comparison set were collected, how fields were coded, and every known weakness in the data.

## 1. Who collected the data

Both the viral-video set (`research/viral_videos.csv`) and the paired ordinary-video comparison set were collected by AI agents on 2026-12-10 (Sydney time). They were not collected through random sampling or by a human coding panel, and URLs were verified by the collecting agents rather than by an independent third party.

## 2. Viral-video dataset (`viral_videos.csv`)

### Sample size and targets

The collection target was 100 talking short-form videos with at least one-third from small accounts (under 50,000 followers). Collection stopped at **81 verified rows** rather than padding with unverified entries:

- **46 Instagram Reels** (22 from accounts under 50,000 followers; 24 from accounts with 50,000 or more followers).
- **35 X videos** (3 from one account under 50,000 followers; 32 from accounts with 50,000 or more followers).
- Across both platforms: **25 videos from 23 unique small accounts (<50,000 followers)** and **56 videos from 40 unique larger accounts (>=50,000 followers)**.

### Platform thresholds and qualification

- **Instagram:** Videos qualified on high raw reach or breakout performance relative to account size (roughly 10x follower count). Views are the public embed page's `video_view_count` (plays). Follower counts are current follower counts read from the embed page on 2026-12-10, so any follower-multiple calculation uses current followers rather than followers at posting time (which can understate the multiple at posting). Likes were read from the same embed page; none of the included Reels had hidden likes.
- **X:** Views are the post's impression count from the X API. Videos qualified on high raw impressions (500k+ views) or roughly 10x normal impressions, defined as the post's impressions divided by the median impressions of that account's other video posts in the window where at least 5 such posts existed. One qualifying X post sat at 8.1x normal impressions but exceeded 500k views, so it qualified on raw views.

### Discovery fallback when Apify failed

Apify scraping actors returned `"Monthly usage hard limit exceeded"` on every call, so Instagram collection ran without Apify or any paid scraper:

- Instagram candidates were discovered from public listing sites (`scrptly.io` learn pages, `viralhooks.org` database pages, and web search results pointing to `picmany.com` and `shorti.ai` reel pages).
- Every Instagram view count, like count, and follower count recorded in `viral_videos.csv` was read directly from Instagram's live public embed page on 2026-12-10, not copied from third-party listing numbers.
- X counts and URLs were fetched directly from the X API on 2026-12-10.

### Inclusion and exclusion calls

- Brand accounts were counted as creators.
- Repeat posts of the same video by one creator across both platforms counted toward a 3-video per-creator cap.
- Three street-interview accounts that appear to be sister accounts of a single show were capped at 1 video each (3 total).
- Narrated AI-generated visuals counted as voiceover over b-roll; one small-account row likely uses synthetic narration.
- Non-English reels (Hindi, Korean, Spanish) were included. Non-English hooks remain translated or recorded as collected in `viral_videos.csv`.
- Excluded: political posts, accident/disaster footage, gambling ads, adult content, music videos, dance and skit clips with no talking, AI-animated character reels, and any clip where a person speaking could not be confirmed.

### How viewing and editing fields were coded

- **Visual and spoken fields:** Each viral video was downloaded to a temporary working location outside this repository and inspected via an **8-frame contact sheet** plus a **speech transcript**. No clips, frames, thumbnails, audio files, or transcripts are committed to this repository.
- **Pace (`pace`):** Computed from automatic scene-cut detection (`<= 2s` average shot length = `fast`, `2 to 5s` = `medium`, `> 5s` = `slow`).
- **Music (`music`):** Estimated heuristically from audio loudness in pauses between speech (`likely` = 47, `unknown` = 22, `no` = 12).
- **Hook line (`hook_first_line`):** First spoken line from the speech transcript, trimmed to 12 words. Where the transcript was garbled, the collector used the visible on-screen caption or title instead. Three rows remain `unknown` because neither audio nor visible captions were readable.
- **Post dates (`post_date`):** UTC dates. Instagram post dates were decoded from reel IDs.
- **Published CSV trimming:** The collector's free-text `why_it_worked` commentary column was removed from `research/viral_videos.csv` (21 columns retained) so the published file contains observed fields rather than causal commentary.

## 3. Paired hit-versus-ordinary comparison

To test whether any editing choice separates a small creator's breakout video from their own typical uploads, a follow-up collection pass gathered ordinary talking videos from the small-account (<50,000 followers) creators in `viral_videos.csv`.

- **Coverage:** 47 verified ordinary Instagram Reels across **17 paired small creators** (up to 3 controls per creator), plus a separate 2-row TikTok comparison for one creator kept outside the main 47-video set.
- **Eligibility rules:** Each creator's typical view count was estimated as the median of their latest 10 to 15 readable, non-pinned videos. Controls had to sit at or below that creator median, be posted within 60 days either side of the paired hit date, and run under 3 minutes.
- **Inspection method:** Controls were inspected directly in the browser player without downloading video files on the retry pass. Durations are browser player runtimes rounded to seconds, and display-rounded `K` view counts were normalized to approximate numbers.
- **Privacy rule:** Labelling named small creators' lower-performing videos as "ordinary" in a public repository is unfair to them. Both `ordinary_videos.csv` and `tiktok_controls.csv` are excluded from this repository and its git history. Only aggregate counts and an anonymized Creator A to Q directional summary are published in [`hit_vs_ordinary.md`](hit_vs_ordinary.md).

### Optional timing-measurement probe (M5)

An optional follow-up probe attempted free, no-login `yt-dlp` on the 17 paired Instagram hit URLs in an external temporary directory outside this repository to measure frame-accurate timing. Six consecutive attempts failed with Instagram `rate-limit reached or login required` (`0/6` OK, exceeding the `>1/3` stop threshold), and an unauthenticated public embed page check exposed zero direct video URLs. The probe stopped immediately without logins or cookies, leaving timing metrics unmeasured. The timing settings in `reel-editor` (pause lengths, caption length, title time) are therefore craft choices, listed as such in `skills/reel-editor/references/evidence.md`.

## 4. Known weaknesses

Read these limitations alongside [`findings.md`](findings.md) and [`hit_vs_ordinary.md`](hit_vs_ordinary.md):

1. **Gathered by AI agents, not sampled, and weighted to large accounts:** The videos were found by AI agents working from a written brief, through listing sites and search, rather than drawn as a random sample or coded by a person watching each one. 56 of 81 come from accounts with 50,000 or more followers where existing audience and name recognition do substantial work.
2. **Automatic scene detection under-counts jump cuts:** `pace` comes from automatic scene-cut detection, which frequently misses jump cuts within the same framing. Treat fast-pace counts as a lower bound, not a true cut rate.
3. **Music coding is unreliable:** `music` was guessed from loudness in pauses between speech and could not reliably separate background music from room or crowd noise (22 of 81 are `unknown`). Make no editing rule from it.
4. **8-frame contact sheets limit visual precision:** Caption word counts, overlay descriptions, and visual fields were read from 8 frames per video rather than real-time frame-by-frame playback, so fine visual details are approximate.
5. **Partial hook coverage on ordinary videos:** Hook lines are known for only 24 of the 47 ordinary videos (all visible titles or captions, not confirmed first spoken lines), and hook types are coded for only 17 of 47.
6. **No frame-accurate timing exists for any video:** Seconds to first word, exact cut count, median seconds between cuts, longest pause, words per minute, and title duration are unmeasured across both hits and ordinary videos.
7. **Six small creators have no ordinary videos:** 6 of the 23 small creators (<50k) have no verified controls. This includes the only small X account (because the public X embed played the hit without providing a creator baseline without sign-in) and 5 Instagram accounts whose public archives had fewer than 10 readable Reels, no eligible talking controls, or no in-window posts at or below the creator's current median.
8. **Instagram date decoding drift:** Some Instagram post dates were decoded from reel IDs, and at least one differs from the displayed platform date by a few days.
9. **Agent-only URL verification:** URLs were verified by the collecting AI agents on 2026-12-10 through the X API and Instagram live embed pages, not independently re-verified by a separate reviewer.
10. **Control-set caveats:** Only 33 of the 47 Instagram controls match the paired hit's exact format (14 are other formats), posting age was not matched identically within the 60-day window (newer posts had less time to accumulate views), and raw control totals weight 3-control creators more heavily than 1- or 2-control creators.
11. **"Widely shared" has a loose floor:** Videos qualified on raw reach or on reach relative to account size, so 9 of the 81 have under 100,000 views (the lowest has 32,353), 8 of them in the small-account subset. Read "viral" in the file names as "widely shared for that account", not as a fixed view count.
12. **"Small account" means small on the posting platform:** Follower counts are for the platform the video was posted on. One creator behind 3 of the 25 small-account rows has 17,480 followers on X and a much larger audience on other platforms, and 2 more rows belong to sister accounts of a show whose main account has 684,389 followers. Five of the 25 small-account rows are therefore not independent small creators, and every "of 25" figure should be read with that in mind.
13. **Opening lines are trimmed to 12 words:** `hook_first_line` was cut at 12 words during collection. 30 of the 78 recorded lines sit at exactly that length and many end mid-sentence, so the column cannot support any rule about how long an opening should be.
14. **Opening-line types were assigned by AI:** `hook_type` labels were chosen by the collecting agents and some are debatable. The counts show which kinds appear in the set. They were not compared between widely shared and ordinary videos, so they say nothing about which kind does better.
