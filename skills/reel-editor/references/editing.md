# Editing guide

How to make the calls in step 3 of `SKILL.md`. Read the whole transcript before deciding anything: the best opening line is often near the end.

These are an editor's working rules, not findings. The study behind this skill did not test any of them.

## The opening line

Treat the first sentence as the one a stranger judges the video by. Look for a line that already exists in the recording and does one of these:

| Kind | What it sounds like |
|---|---|
| Result | "I doubled my income the month I stopped billing hourly." |
| Number | "Three packages replaced forty custom quotes." |
| Strong claim | "Charging by the hour is the biggest mistake freelancers make." |
| Question | "Why do the busiest freelancers earn the least?" |
| Story | "Last March a client asked me for a refund." |

How to choose:

- Prefer a line that makes sense with no context. "And that changed everything" fails. "I stopped billing by the hour" works.
- Prefer a short one. Under about fifteen words is a guide, not a limit. A longer line that lands beats a short one that does not.
- A line that promises what the rest of the video delivers is better than a line that merely sounds dramatic.
- It has to be a whole line. The editor moves whole sentences, because half a sentence leaves the other half stranded.
- After moving it, read the first three lines in their new order. If the second line starts with "So" or "And" and now reads oddly, drop that line or pick a different opener.
- If the best line is already first, pass no `--hook`.
- If no line works, say so plainly, suggest one or two openers the user could record in their own words, and deliver the edit without a moved line.
- An opening can be more than one line: `--hook 9-10` moves both, in order.

The moved line is taken out of its original place, so it is heard once.

## What to drop

Cut these:

- **Earlier takes.** The speaker starts a sentence, stops, and says it again. `prepare` marks likely ones with "looks like an earlier take of N". Keep the last complete take.
- **Warm-up.** "Hey everyone, welcome back", "So today I want to talk about". The title already says what the video is about.
- **Throat-clearing between points.** "So, yeah", "Anyway", "Where was I".
- **Tangents.** A story or aside that does not serve the one point of the video.
- **A weak ending.** "So yeah, that is it". End on the last strong line instead.

Keep these:

- Anything that changes the meaning if removed: a "not", a condition, a caveat.
- The setup a later line depends on.
- The speaker's own phrasing and rhythm. The aim is the same person, tighter, not a different person.

Fillers (um, uh, ah) and long pauses are removed without being asked. Use `--keep-fillers` for a speaker whose "um" is part of how they talk.

## The title

Three to seven words, on screen from the first frame, saying what the viewer gets:

| Weak | Better |
|---|---|
| "Pricing tips" | "Stop billing by the hour" |
| "My thoughts on freelancing and pricing and clients" | "The pricing mistake freelancers make" |
| The opening line, word for word | A different angle on the same promise |

The title and the opening line work as a pair: one is read while the other is heard. Two angles on the same promise give the viewer more than the same words twice. A title that does not fit clear of the speaker's face is flagged by the check. Shorten it.

## Pictures and clips

Attach each one to the phrase it shows:

```
--overlay "pricing-page.png@three packages instead of one quote"
--overlay "invoice.png@doubled my income@3"
--overlay "receipt.png@every single quarter@4@card"
```

In place of the phrase, a line number works too (`chart.png@5` shows it during line 5), and a clip with no speech takes a time in the source instead (`chart.png@12.5s`). After the file and the phrase come two optional parts, in either order: seconds on screen, and `card`. Without them the picture takes the whole frame for as long as the phrase takes, with a minimum of two and a half seconds: a tall one edge to edge, a wide one whole over a blurred copy of itself. With `card` it floats over the speaker with rounded corners instead, which suits a small screenshot the speaker is pointing at. Captions stay on top of every overlay. A clip is never shown for longer than it runs.

Two or three overlays in a one-minute video is plenty. Do not cover the opening line: let the viewer see the speaker first.

## Zooms

`--zoom "that is a mistake"` punches in on the speaker for that phrase and back out after it. Use it on one or two lines that carry the point. `--punch-cuts` alternates a slight zoom on every cut, which softens the jump in a clip with many cuts.

## Length

Do not cut to hit a length. A tight ninety seconds beats a rushed forty-five. If the edit runs past about two minutes, tell the user which section you would lose and let them decide.

## An example, start to finish

Transcript from `prepare`:

```
 1  0:01.2-0:03.7  Um, so, hey everyone, welcome back.       <- filler removed: Um,
 2  0:05.8-0:08.9  Today I want to talk about pricing your freelance work.
 3  0:11.5-0:14.4  Most freelancers charge by the hour, and that is a mistake.
 4  0:17.1-0:19.7  I doubled my income the month I stopped billing hourly.
 5  0:21.9-0:23.5  Here is exactly how I did it.
 6  0:24.9-0:27.4  First, I priced the outcome, not the time.
```

Calls: lines 1 and 2 are warm-up, so drop them. Line 4 is a result and stands alone, so it opens. Line 3 then follows it naturally. The title takes a different angle from the opener.

```
python3 <SKILL_DIR>/scripts/reel.py render talk.mp4 \
  --title "Stop billing by the hour" \
  --hook 4 \
  --drop 1-2
```
