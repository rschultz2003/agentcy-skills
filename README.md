# agentcy-skills

**Turn one take into a finished short. Free, on your own machine, no API keys.**

Two skills for any AI coding agent. `reel-editor` takes a raw talking clip and returns a vertical video with the pauses cut, the speaker framed, a title on the first frame and captions burned in. `hook-writer` finds the line to open with. They are built for people who make their own videos and would rather be making the next one.

![A wide raw clip on the left becomes three finished vertical frames on the right: a title on the first frame, captions under the speaker, and a picture shown over the speaker](docs/before-after.png)

<sub>A generated demo, not real footage. The presenter is a drawing and the transcript is scripted, because a drawing has no voice. Finding the speaker, cutting the pauses, drawing the text and rendering are the tool's own work. Made by [`scripts/make_demo.py`](scripts/make_demo.py).</sub>

## Install

```bash
npx skills add rschultz2003/agentcy-skills
```

Then tell your agent:

> Edit talk.mp4 into a reel.

The first time, the agent runs a one-off check that downloads a speech model (about 460 MB). You need [ffmpeg](https://ffmpeg.org/download.html) and Python 3.10 or newer. Nothing is uploaded and there is nothing to pay for.

Prefer to copy files yourself? Each folder under `skills/` is self-contained. Copy `skills/reel-editor` and `skills/hook-writer` into your agent's skills folder.

## reel-editor

One command does the whole edit:

```bash
python3 skills/reel-editor/scripts/reel.py render talk.mp4 \
  --title "Stop billing by the hour" \
  --hook 4 \
  --drop 1-2
```

Your agent writes that command for you. It reads the numbered transcript and decides what the title is, which line should open the video, and which lines to lose. The script then:

- **Cuts the dead air.** Long pauses are shortened and the ums the speech model hears are removed. Pauses are measured against each clip's own background level, so steady room noise does not hide them.
- **Frames the speaker.** A bundled face detector finds them wherever they stand in a wide shot and crops around them. With no face, or two people, it keeps the whole picture instead.
- **Opens on the line you choose.** Any sentence from the recording can be moved to the front, and any line can be dropped.
- **Adds the title and captions.** The title is placed clear of the face, and the check says so when it cannot be. Captions never run across the end of a sentence and are timed from what was kept, so a cut cannot leave them behind.
- **Shows your pictures on cue.** Attach a screenshot or a clip to the phrase it illustrates.
- **Levels the sound** to -14 LUFS, a common loudness for online video.
- **Checks its own work.** Every render ends with a report measured from the finished file.

This report is from a 46 second test clip with computer-generated speech, with one line moved to the front and two dropped:

```text
Edit check: talk-reel.mp4
  [ ok ] Format    1080x1920, 30 fps, 22.7s
  [ ok ] Speaker   Face in frame in 6 of 6 sampled frames (crop framing).
  [ ok ] Title     On screen from the first frame, 2 lines, under the speaker's chin.
  [ ok ] Captions  29 captions, timed from the kept speech, 6 of 6 sampled are on screen.
  [ ok ] Sync      64 of 66 caption words heard back. Typical offset 0.01s, nine in ten within 0.04s, largest 0.12s.
  [ ok ] Pauses    Longest pause 0.45s. Removed 23.2s in total.
  [ ok ] Loudness  -14.1 LUFS, peak -0.9 dB.
All checks passed.
```

The Sync line appears with `--listen`, which transcribes the finished video and measures how far each caption is from the moment its word is heard.

Three looks are built in, with their fonts bundled so the result is the same on every machine:

![The same frame in three caption styles: clean, punch and boxed](docs/styles.png)

The `punch` look in motion, from the same generated clip:

![Nine seconds of a finished video: a title, then captions where each word lights up as it is said](docs/demo.gif)

Want to test two openings against each other? Add `--variant "3 :: another title"` and get both versions from one run.

Full guide: [`skills/reel-editor/SKILL.md`](skills/reel-editor/SKILL.md). Every option: [`references/options.md`](skills/reel-editor/references/options.md).

## hook-writer

Give it a topic, a draft script or a transcript. It returns ten openings in your voice, each with the few words that go on screen, picks one and says why:

```text
 1. "I doubled my income the month I stopped billing hourly."
    Title: Stop billing by the hour          result, said
 2. "Why do the busiest freelancers earn the least?"
    Title: The hourly rate trap              question, new

Pick: 1. It is a result, it is already in the recording, and the video
spends its whole length explaining exactly how.
Test against: 2.
```

Lines marked `said` are already in your recording, so `reel-editor` can move them to the front with no re-shoot. Lines marked `new` need recording. It needs no tools at all, so it also works pasted into any chat.

Full guide: [`skills/hook-writer/SKILL.md`](skills/hook-writer/SKILL.md).

## What it will not do

- **It will not predict views.** The check tells you the edit is clean. Nobody can tell you from a file how a video will do.
- **It will not invent speech.** An opening line has to be something you said.
- **It will not catch every um.** One the speech model does not hear stays in.
- **It will not add pictures you did not supply**, or music.

## Where this stands

Version 2 was rebuilt and tested on Linux with ffmpeg 6.1 and 9.0, on generated clips and computer-generated speech. [`proof/README.md`](proof/README.md) lists what was measured and how, including what an independent review found and what was done about it.

Not yet proven, so treat the first run on each as a test:

- Real footage of real people, and real voices. The face detector and the cutter are built for them and have only been tested on stand-ins.
- macOS and Windows. Nothing in the code is specific to Linux, but they have not been run.
- HDR recordings from recent phones. The conversion is written but untested on real HDR files.
- Music or traffic under the voice. Steady room noise is handled. Louder or changing sound makes the tool fall back to cutting more cautiously, and it says when it has.
- Languages other than English. Fillers are only removed from English, and right-to-left scripts are not laid out correctly yet.

If something breaks on your clip, [open an issue](https://github.com/rschultz2003/agentcy-skills/issues) with the output of `reel.py doctor`.

## The research

The defaults (title on the first frame, captions, pictures over the speaker, no forced fast cuts) come from a small study of 81 widely shared short videos, published here with its data, its method and its weaknesses.

Its main finding is a caution. When 17 small creators' most shared video was compared with 47 of their own ordinary ones, no edit separated them: where it could be checked, the ordinary videos had the title and the captions too. These edits are a baseline, not a cause. The skills get you to that baseline quickly so your time goes into the idea.

Read it: [`research/README.md`](research/README.md).

## Requirements

- Python 3.10 or newer
- ffmpeg
- Python packages: `pillow`, `numpy`, `onnxruntime`, `faster-whisper`

`python3 skills/reel-editor/scripts/reel.py doctor --fix` checks all of it, downloads the speech model, runs a test edit and prints the exact command for anything missing. `hook-writer` needs none of this.

Works with any agent that can read a skill folder and run a shell command.

## Contributing and licence

Issues and pull requests are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

The code is MIT licensed. Bundled with `reel-editor`, under their own licences, which sit beside the files:

- Fonts: Montserrat, Archivo Black and Anton, SIL Open Font License 1.1.
- Face detector: YuNet, MIT, from the OpenCV model zoo.

## Credit

Built by Reuben Schultz ([@reubendorje](https://x.com/reubendorje)) at [The Agentcy](https://theagentcy.io).
