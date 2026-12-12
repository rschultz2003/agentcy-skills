# What the defaults are based on

The defaults in this skill come from a small study published in full in the repository this skill ships from (`research/`): 81 short talking videos that were widely shared on Instagram and X, 25 of them from accounts with fewer than 50,000 followers, plus a comparison of 17 small creators' most shared video against 47 of their own ordinary ones.

## What the counts say

| What | In the 81 videos | In the 25 from small accounts |
|---|---|---|
| Text on screen in the first second | 69 of 81 | 25 of 25 |
| Captions burned in | 64 of 81 | 24 of 25 |
| Pictures, clips or other overlays | 57 of 81 | 21 of 25 |
| Punch-in zooms | 30 of 81 | 9 of 25 |
| Fast cutting (2 seconds or less per shot) | 6 of 81 | 2 of 25 |
| Length, median | 65 seconds | 59 seconds |

So the skill puts a title on the first frame, burns captions in, asks for pictures rather than inventing them, leaves zooms off unless asked, and removes dead air without forcing fast cuts.

## What the counts do not say

In the 17-creator comparison, none of these edits separated a creator's most shared video from their ordinary ones. Where it could be checked, the ordinary videos had the title, the captions and the overlays too. These edits are what widely shared small-account videos have in common with each other. They are a baseline, not a cause. This skill gets a video to that baseline quickly. It does not make a video more likely to be shared, and nothing here should be read as saying so.

The study is also small and was not randomly sampled: the videos were collected and labelled by AI agents, most come from larger accounts, and some labels (pace, music) are unreliable. The method notes in the repository list every weakness.

## Not measured at all

These defaults are craft choices, not findings:

- Pauses up to 0.45 seconds are left alone and longer ones are shortened to 0.25 seconds.
- Captions show up to three or four words at a time and never run across the end of a sentence.
- The title stays on screen for four seconds.
- Sound is levelled to -14 LUFS, a common target for online video.
- Text stays out of the top 270 and bottom 340 pixels, where apps draw their own buttons and labels.
