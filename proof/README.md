# What was tested, and what was not

Version 2 of `reel-editor` replaced the whole editing pipeline. This page records what was measured before it shipped, on what, and where the gaps are. Every number here came from running the code. None is estimated.

## The clips

No recorded footage is in this repository, and none was needed for the tests that run on every change: those build their own clips from a drawn presenter and shaped noise (see `tests/reel_fixtures.py`).

The measurements below used three extra clips made for this purpose and kept out of the repository:

- **talk**: 46 seconds, 1920x1080, a still portrait placed 70% of the way across the frame, with computer-generated speech: twelve sentences, long pauses between them, and three fillers.
- **noisy**: the same speech in a vertical frame with steady background noise at -45 dB.
- **long**: the talk clip six times over, 4 minutes 36 seconds.

Computer-generated speech has clipped word starts, so the speech model mishears a few first words ("Oday" for "Today"). That is a property of the test voice. It is useful here: it is how the fuzzy matching of misheard lines was found wanting and fixed.

## Results

Run on Linux, two CPU cores, Python 3.13, ffmpeg 6.1.1 unless stated.

| What was checked | Result | Version 1 on the same clip |
|---|---|---|
| Fresh install with the newest speech packages (faster-whisper 1.2.1, PyAV 19.0.2) | `doctor` prints Ready, render completes, all checks pass | Crashed in transcription |
| Speaker standing 70% across a wide frame | Face in frame in 6 of 6 sampled frames | Cropped out of the frame, and the scorecard did not notice |
| Pauses in a noisy room | 18.5 s removed (18.1 s from the same speech in a quiet room) | 0.74 s removed |
| Captions after moving one line to the front and dropping two | 64 of 66 caption words heard within a second of their caption, typical offset 0.01 s, worst 0.04 s | Captions stayed on screen for removed speech and ran about 2.4 s late |
| Captions that run across the end of a sentence | 0 of 29 | 9 of 27 |
| Fillers left in the audio | None heard when the result was transcribed again | Not measured |
| Loudness | -14.0 to -14.1 LUFS on every run, peaks at or under -0.8 dB | Not levelled |
| A long edit: 4 min 36 s, 73 cuts | 467 of 488 words in sync, typical offset 0.01 s. ffmpeg peak memory 432 MB, 116 s to render, check and listen | Not run |
| The same long edit with one source input per cut (the first design tried) | Peak memory 3.2 GB | |
| ffmpeg 9.0.2 instead of 6.1.1 | Every check passes, including overlays, zooms, a moved line and the long edit | Not run |
| Other shapes of clip | No face: whole picture kept. Two people: whole picture kept. Taller than 9:16: cropped on height around the face. Square: cropped around the face. No sound: renders without captions. No speech: renders and says so | Not run |

"Heard" means the finished video was transcribed again and each caption word was matched to the same word in that transcript. It is the `--listen` option, and anyone can run it on their own edit.

## Bugs this found

Listening to the output, rather than trusting the plan, found three faults in the first draft of version 2. All are fixed and each has a test:

- A filler at the very start of a clip stayed in the audio, because the speech model had stretched its time back into the silence before it.
- A real one-word sentence ("Second,") was cut as if it were a breath, for the same reason.
- A check for whether a caption was on screen sampled the wrong frame for very short captions and reported a false failure.

## The tests that run on every change

- 64 unit tests for the cutting, caption, layout, drawing and face-detection logic. They need numpy, Pillow and onnxruntime.
- 9 end-to-end tests that build clips, run the real pipeline through ffmpeg and inspect the result: an off-centre speaker, a noisy room cut as tightly as a quiet one, an overlay that shows only when scheduled, a clip with no face, a clip with no sound, a tight close-up, and a spoken clip with a moved line, a dropped line and the sync check.
- 36 tests for the research counts and repository rules.

Run them with `bash scripts/verify.sh --no-status`.

## Not tested

- **Real footage of real people, in variety.** The stand-ins are a still portrait and a drawing. Moving speakers, glasses, hats, low light, two-camera cuts and shaky handheld shots have not been run.
- **Real voices.** All speech in these tests is computer-generated.
- **macOS and Windows.** Everything above ran on Linux.
- **HDR recordings.** The conversion to standard colour is written and has not been run on a real HDR file.
- **Languages other than English.**
- **Clips longer than five minutes.**
- **How any of this affects views.** Nothing here measures that, and nothing here claims it.
