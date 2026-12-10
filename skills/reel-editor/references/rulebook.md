# Reel Editor Rulebook

Defaults used by `reel-editor`, grounded in 81 viral talking videos (46 Instagram, 35 X; 25 from small accounts under 50k followers) and a 17-creator comparison against 47 of those same creators' ordinary videos.

## Table Stakes, Not Causal Triggers

In the 17-creator hit-versus-ordinary comparison (47 ordinary videos compared only with each creator's own hit), **no edit separated a creator's hit from their ordinary videos**:

| Edit | Hits (17) | Ordinary (47) |
|---|---|---|
| Text in first second | 17 of 17 | 20 yes, 0 no, 27 not checked |
| Burned-in captions | 17 of 17 | 37 yes, 0 no, 10 not checked |
| B-roll or overlays | 14 of 17 | 32 yes, 15 not checked |

Rules 1, 2, and 3 below (frame-1 title, captions, overlays) are **table stakes** shared by both hits and ordinary videos from small creators. `reel-editor` applies them consistently, while never claiming that editing choices cause higher views.

## Defaults Table

Every measured rule cites its exact dataset count. Every unmeasured setting is labelled `default, not measured` or notes its measurement limitation.

| Setting | Default | Basis |
|---|---|---|
| Title on screen from frame 1 | On | 69 of 81 overall; 25 of 25 small accounts |
| Burned-in captions | On, plain style | 64 of 81 overall; 24 of 25 small accounts; plain 43 vs highlight 21 (of 17 without captions, 16 are accounts over 50k) |
| Word-by-word highlight | Available, off | 21 of 81 (43 vs 21 against plain captions) |
| Caption size and words on screen | 3 words, lower-middle | default, not measured (approximate from 8 frame samples per video) |
| Overlays, b-roll, or inserts | Requested from user once | 57 of 81 overall; 21 of 25 small accounts |
| Target length | Warn outside 45 to 90s, never force | median 65s, middle half 45 to 93s; small accounts median 59s, middle half 46 to 76s; under 60s is 35 of 81 |
| Cut pacing | Remove silence and filler only | fast pace 6 of 81 (slow 44, medium 31); scene detection under-counts jump cuts |
| Longest pause kept | 0.4s | default, not measured |
| Time before first word | Under 0.5s | default, not measured |
| Reframing to 9:16 | Static crop with `--x-offset` | default, not measured |
| Punch-in zooms | Off unless lines are marked | 30 of 81 |
| Background music | Off | data unreliable (guessed from loudness; no rule made) |

## Rule Details

### 1. Frame-1 title (69 of 81; 25 of 25 small accounts)

Place a clear, concise title in the top safe zone from frame 1 (`t=0`). Hold it for the opening seconds or the full clip.

### 2. Burned-in captions (64 of 81; 24 of 25 small accounts)

Default to plain 3-word chunks (`43 vs 21` over word-by-word highlight) in the lower-middle safe zone. Offer `--caption-style highlight` when requested. Keep caption text high-contrast so it stays legible over bright backgrounds.

### 3. Visual variety via overlays (57 of 81; 21 of 25 small accounts)

Photos, screenshots, charts, product shots, and clips all count. If the user supplies none, ask once for 2 or 3 images or clips and continue without them if declined.

### 4. Natural pacing, silence and filler removal only (fast pace 6 of 81)

Trim dead air longer than 0.4s (`-40dB` gentle threshold with word-tail padding so soft word endings are preserved) and standalone filler words (`um`, `uh`, `erm`, `hmm`). Do not force rapid jump cuts. Because automatic scene detection under-counts jump cuts, treat this as "fast cutting is not required" rather than "slow is better."

### 5. Length guidance (median 65s; 45 to 90s target)

Warn in `plan_edit.py` and `score.py` if the cut clip falls under 45s or over 90s, but never drop content or pad footage to force a duration. Only 35 of 81 viral clips were under 60 seconds, and in the 17-creator comparison length had no consistent direction (8 hits were longer than all of that creator's ordinary videos, 6 were shorter than all of them).

### 6. Opening line and hook move (off by default)

Move a stronger line to the start only when the user supplies `--hook-line` or `--hook-json` from `hook-writer`. In the dataset, question (21 of 81; 8 of 25 small accounts) and story open (17 of 81; 6 of 25 small accounts) lead among small accounts.

### 7. Punch-in zooms (30 of 81)

Off by default. Enable only on emphasis ranges explicitly marked via `--zoom-lines` or edited into `edl.json`.

### 8. Music (off; data unreliable)

Music presence in the dataset was guessed from loudness and is treated as unreliable. `reel-editor` leaves music off by default.
