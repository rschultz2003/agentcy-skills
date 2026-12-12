---
name: reel-editor
description: Edit a raw talking-to-camera video into a finished vertical short for Reels, TikTok or Shorts by cutting pauses, filler and retakes, framing the speaker, and adding an opening title, captions and b-roll, all on this machine with no upload.
---

# Reel Editor

One raw clip in, one finished 1080x1920 video out: pauses and filler cut, the speaker framed, a title on the first frame, captions burned in, sound levelled, and a measured check of the result. Everything runs on this machine through one script. Nothing is uploaded and no API key is needed.

```
python3 <SKILL_DIR>/scripts/reel.py <command>
```

`<SKILL_DIR>` is the folder this file is in.

## Your job

The script cuts, frames and renders. You are the editor: you read what was said and decide what the video is about, which line opens it, which lines go, and how names are spelled. A tool cannot make those calls, and they are most of what separates a good edit from a tidy one.

## Rules

- Never change or overwrite the source clip.
- Use only words the speaker said. The opening line must come from the transcript. If nothing in the recording works as an opener, say so and suggest they record one. Do not invent speech.
- Do not open with a list of questions. Make the editorial calls yourself, render, show the result, then offer changes.
- Cut for clarity, never for meaning. If a cut would change what the speaker is claiming, keep the line.
- Never promise views. The check measures the edit. It says nothing about how a video will perform.

## Steps

### 1. First run on a machine

```
python3 <SKILL_DIR>/scripts/reel.py doctor --fix
```

This checks ffmpeg and the Python packages, downloads the speech model once (about 460 MB), and runs a short test edit. If a line says FAIL, give the user the install command that `doctor` prints, then run it again. Skip this step once it has printed `Ready.`

### 2. Read the clip

```
python3 <SKILL_DIR>/scripts/reel.py prepare CLIP
```

This prints the clip's shape, where the speaker is, and the transcript as numbered lines with notes: fillers that will be removed and lines that look like an earlier take. On a laptop it takes roughly a quarter of the clip's length.

### 3. Make the editorial calls

Read the whole transcript, then decide:

1. **Spelling.** Captions are burned in, so fix names and terms the speech model got wrong: `reel.py fix WORK --replace "post grass=>Postgres"`. `WORK` is the folder `prepare` printed.
2. **What to drop.** Earlier takes of a line the speaker says again, false starts, warm-up ("hey everyone, welcome back"), and tangents that do not serve the point. When unsure, keep it.
3. **The opening line.** Find the line a stranger would least want to scroll past: a result, a number, a strong claim, a question. If it is not already first, pass it as `--hook` and it moves to the front. It must be a whole line. Give part of one and the whole sentence moves, with a note saying so. Read the new order through once: the second line must still make sense after it.
4. **The title.** Three to seven words on screen from the first frame that say what the viewer gets. Do not repeat the opening line word for word. If the `hook-writer` skill is installed, use it for the title and for opening-line options.
5. **The look.** `clean` (default: white text, dark outline), `punch` (large capitals, each word lights up as it is said), or `boxed` (calm, dark text on a white box). Match the speaker's tone, or use what the user asks for.
6. **Pictures and clips.** If the user supplied screenshots, photos or b-roll, attach each to the phrase it illustrates. If they supplied none, do not invent any. Mention once, after delivery, that two or three would give the viewer something else to look at.

`references/editing.md` has worked examples of each call.

### 4. Render

One command does the cut, framing, title, captions, sound and the check:

```
python3 <SKILL_DIR>/scripts/reel.py render CLIP \
  --title "Stop billing by the hour" \
  --hook 4 \
  --drop 1 --drop 2 \
  --style punch \
  --overlay "chart.png@three packages instead of one quote"
```

A line is named by its number in the printed transcript (`--hook 4`, `--drop 1`, `--drop 6-8`) or by its words (`--drop "so, hey everyone, welcome back"`). Numbers are exact, so prefer them for whole lines. Words are for part of a line, which is what `--overlay` and `--zoom` usually want: copy them from the transcript. A misheard word in a long phrase is tolerated, but a short phrase must match exactly. A number means a line everywhere, so `--overlay "chart.png@5"` shows the picture during line 5. Numbers refer to the transcript as last printed, so print it again after a `fix`.

The video is saved as `CLIP-reel.mp4` in the current folder unless `--out` is given. Rendering takes roughly half the clip's length, and running `render` again with different choices does not transcribe again.

Most used options (all of them are in `references/options.md`):

| Option | What it does |
|---|---|
| `--title TEXT` | Title on screen from the first frame, for 4 seconds (`--title-seconds 0` keeps it up) |
| `--hook LINE` | Move a spoken line to the very start (a number or its words) |
| `--drop LINE` | Cut a line, a range of lines, or a phrase (repeat for more) |
| `--style clean\|punch\|boxed` | Caption and title look |
| `--overlay "FILE@PHRASE"` | Show a picture or clip, full frame, while a phrase (or a numbered line) is spoken |
| `--zoom PHRASE` | Punch in on the speaker while a phrase is spoken |
| `--variant "HOOK :: TITLE"` | Also render another version with a different opening and title |
| `--framing fit` | Keep the whole wide picture instead of cropping to the speaker |
| `--listen` | Also listen to the finished video and measure how closely the captions are timed to the speech |

### 5. Read the check and look at the result

`render` ends with an edit check. Every line is measured from the finished file:

```
[ ok ] Speaker   Face in frame in 6 of 6 sampled frames (crop framing).
[look] Title     "..." does not fit clear of the speaker's face. Shorten it.
```

Fix every `[FAIL]`. Read every `[look]` and act on it or tell the user why it is fine. Then look at the edit itself:

```
python3 <SKILL_DIR>/scripts/reel.py sheet CLIP-reel.mp4
```

This saves one picture with six frames from across the video. If you can view images, open it and check the title, the framing and the captions with your own eyes. If you cannot, tell the user where it is.

| The check says | Do this |
|---|---|
| Title does not fit clear of the face | Shorten the title, then render again |
| Speaker sits outside the frame | Render again with `--framing fit` |
| A caption has a wrong word | `reel.py fix WORK --replace "wrong=>right"`, then render again |
| "The opening line was widened to the whole sentence" | Read the new first lines. If they no longer make sense, pick a different opener |
| "The fonts cannot draw ..." | Emoji and some symbols are left off. Reword the title if it needed them |
| Sync says to look at a word | Play that second of the video. If the caption is late, report it |
| Longest pause feels slow | Render again with `--max-pause 0.3 --pause 0.18` |
| The cut feels rushed | Render again with `--max-pause 0.6 --pause 0.35` |
| Background sound too close to the voice | Pauses were cut cautiously from the transcript. Ask the user to listen once |

### 6. Hand it over

Tell the user, in a few lines: where the video is, its length before and after, what you cut and why, which line you opened with, and anything the check flagged that you left alone. Then offer one next step, such as another style or two more openings with `--variant`.

## Testing openings

Nobody can tell in advance which opening will work, so render two or three and let the audience choose:

```
python3 <SKILL_DIR>/scripts/reel.py render CLIP --title "Stop billing by the hour" --hook 4 \
  --variant "3 :: The pricing mistake freelancers make"
```

This saves `CLIP-reel.mp4` and `CLIP-reel-v2.mp4`. In a variant, the part before `::` is the opening line (a number or its words) and the part after is the title. Each variant keeps every other choice and changes only those two.

## More

- `references/editing.md`: how to choose the opening line, the cuts and the title, with examples.
- `references/options.md`: every option, the three looks, where text sits and why, files written, and troubleshooting.
- `references/evidence.md`: what the defaults are based on, and what that evidence does not show.
