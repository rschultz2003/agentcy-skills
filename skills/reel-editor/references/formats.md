# Reel Editor Format Notes

Format breakdown from the 81-video dataset (46 Instagram, 35 X; 25 from small accounts under 50k followers). Only formats with 5 or more videos carry format notes; thinner formats are listed below without rules.

## Formats With 5 or More Videos (60 of 81)

| Format | Count (n) | Median length | Captions | Notes |
|---|---|---|---|---|
| Podcast or interview clip | 18 | 60s | 17 of 18 | Half use word-by-word highlight captions. Question hooks lead (7 of 18). 9 end on a punchline or emotional line. Little b-roll (6 of 18). |
| Talking head | 14 | 64s | 10 of 14 | Bold-claim hooks lead (6 of 14). 10 of 14 use overlays or b-roll. |
| Voiceover over b-roll | 10 | 75s | 6 of 10 | The on-screen title carries the hook. Medium pace is most common. |
| Handheld vlog or POV | 7 | 83s | 5 of 7 | Story opens lead (4 of 7). Minimal editing: 6 of 7 read as slow pace, with no zooms. |
| Street interview | 6 | 77s | 6 of 6 | Question hooks lead (5 of 6). All 6 end on a punchline. 5 of 6 use sticker or logo pops. |
| Green screen over images | 5 | 65s | 5 of 5 | All 5 are small accounts under 50k followers. 4 of 5 end on a hard cut. |

## Small-Account Breakout Cluster

Among the 25 videos from accounts under 50k followers, 13 of 25 cluster in three formats:

- Green screen over images: 5 of 25
- Street interview: 4 of 25
- Voiceover over b-roll: 4 of 25

When editing for a small account, confirm whether the clip fits one of these formats only if it is not already obvious from `inspect_clip.py` and the exported sample frames.

## Seen, Too Few to Make Rules (21 of 81)

These formats appeared in fewer than 5 videos in the dataset. Do not apply format-specific rules; fall back to the universal baseline defaults in `references/rulebook.md`.

| Format | Count (n) |
|---|---|
| Hands-on demo with voiceover | 4 |
| Live stage talk or Q and A | 4 |
| Split-screen talking head over product footage | 3 |
| Screen demo with voiceover | 3 |
| On-location interview | 2 |
| Walking and talking | 2 |
| Reposted clip in a quote-card frame | 1 |
| Scripted skit | 1 |
| Fly-on-the-wall candid | 1 |
