# What was tested, and what was not

Version 2 of `reel-editor` replaced the whole editing pipeline. This page records what was measured before it shipped, on what, and where the gaps are. Every number here came from running the code. None is estimated.

## The clips

No recorded footage is in this repository, and none is needed for the tests kept with the code: those build their own clips from a drawn presenter and shaped noise (see `tests/reel_fixtures.py`).

The measurements below used three extra clips made for this purpose and kept out of the repository:

- **talk**: 46 seconds, 1920x1080, a still photograph of a person placed 70% of the way across the frame (the public-domain sample portrait that ships with the scikit-image library), with computer-generated speech: twelve sentences, long pauses between them, and three fillers. The picture does not move.
- **noisy**: the same speech in a vertical frame with steady background noise at -45 dB.
- **long**: the talk clip six times over, 4 minutes 36 seconds.

Computer-generated speech has clipped word starts, so the speech model mishears a few first words ("Oday" for "Today"). That is a property of the test voice, and it turned out to be useful: it is how the matching of misheard lines was found wanting and fixed.

## Results

Run on Linux, two CPU cores, Python 3.13, ffmpeg 6.1.1 unless stated.

| What was checked | Result | Version 1 on the same clip |
|---|---|---|
| Fresh install with the newest speech packages (faster-whisper 1.2.1, PyAV 19.0.2) | `doctor` prints Ready, render completes, all checks pass | Crashed in transcription |
| Speaker standing 70% across a wide frame | Face in frame in 6 of 6 sampled frames | Cropped out of the frame, and the scorecard did not notice |
| Pauses with steady background noise | 18.5 s removed (18.1 s from the same speech in a quiet room) | 0.74 s removed |
| Caption timing after moving one line to the front and dropping two | 64 of 66 caption words heard within a second of their caption. Typical offset 0.01 s, nine in ten within 0.04 s, largest 0.12 s | Captions stayed on screen for removed speech and ran about 2.4 s late |
| Captions that run across the end of a sentence | 0 of 29 | 9 of 27 |
| Fillers left in the audio | None heard when the result was transcribed again | Not measured |
| Loudness | -14.0 to -14.1 LUFS on every run, peaks at or under -0.7 dB | Not levelled |
| A long edit: 4 min 36 s, 73 cuts | 468 of 489 words heard within a second of their caption, typical offset 0.01 s, largest 0.29 s. ffmpeg peak memory 420 MB. 123 s to render, check and listen | Not run |
| The same long edit with one source input per cut (the first design tried) | Peak memory 3.2 GB | |
| ffmpeg 9.0.2 instead of 6.1.1 | Every check passes, including overlays, zooms, a moved line and the long edit | Not run |
| Other shapes of clip | No face: whole picture kept. Two people: whole picture kept. Taller than 9:16: cropped on height around the face. Square: cropped around the face. No sound: renders without captions. No speech: renders and says so | Not run |

How to read the caption timing figures. They come from `--listen`, which transcribes the finished video again and matches each caption word to the same word in that transcript. It uses the same speech model that wrote the captions, so it measures timing, not spelling: a word the model mishears the same way twice still counts. The largest offset is taken over words of four letters or more, because a short word such as "I" is easily paired with the same word a moment later.

## What an independent review found

Before merging, a second reviewer that had not seen the work was asked to break it. It ran the editor on clips and settings the first round had not tried: frame rates from 15 to 120, variable frame rate, a rotated phone clip, sound that starts late, mono and 5.1 sound, 4K, odd sizes, and awkward file names. Using a flash on screen timed against a tone, it found picture and sound stayed together across all of them. After the fixes below that was measured again at 23.976, 25, 29.97, 30 and 60 frames a second, with variable frame rate, rotation and non-square pixels: the tone and the flash start within 32 milliseconds of each other, which is under one frame.

It also found real faults. These were fixed, and each now has a test:

- A title of 18 words or more made the layout search run for minutes. Long titles are now laid out directly and one that cannot fit the frame is refused with a message.
- One emoji in a title swapped the whole title into a fallback font that lacked the Latin letters. A character the fonts lack is now left off, with a note, and the style's font is kept.
- A `#` or `?` in a folder name broke every render with captions. Layer files are now passed to ffmpeg by bare name from inside their own folder.
- `--no-loudness` did nothing. It now applies no gain, filter or limiter.
- The check printed "ok" for a title and captions it could not verify when its working files were missing. It now says it could not check.
- The caption timing line called its 90th percentile the "worst". It now reports the typical offset, the nine in ten figure and the largest, each by name.
- A line moved to the front kept its own ums and pauses. It is now tightened like everything else.
- Passing half a sentence as the opening line left the other half stranded. The whole sentence now moves, with a note.
- Fillers were removed in every language, which deletes real words in German, Dutch and Portuguese. They are now removed from English only.
- Unexpected input (a missing font, an unreadable picture, a malformed choices file) showed a Python traceback. It now gets a plain message.
- GIF and TIFF pictures and file names containing `@` were rejected. A picture is now recognised by opening it, not by its name.
- Sound longer or shorter than the picture left the two streams different lengths.
- Clips at 29.97 and 23.976 frames a second were written at slightly wrong rates.
- In the default look the title and the captions were the same white outlined type and read as one block. The title is now a white box with dark text.

It also found a caption that appeared half a second late because the speech model had squeezed a word into two hundredths of a second. Words squeezed like that now get their sound back, and a caption that would flash by borrows time from the next.

## What the second check found

A third agent then checked the fixes against the review, by running each fault's trigger again and by undoing fixes to see whether a test noticed. It confirmed every fix above and found more:

- Three fixes had no test that would notice them being undone: the `--no-loudness` flag, GIF and TIFF pictures, and a malformed choices file. Each has one now.
- Asked to open on a one-word line that the speech model had placed inside a pause, the editor lost the word and moved nothing, without saying so. It now leaves the order as recorded and says why.
- A title made only of emoji drew an empty box, and the check passed it. No title is added now, with a note.
- `"loudness": true` in a choices file was read as a target of 1 LUFS and made the sound far too loud. It now means the usual target, and a value that is not a sensible target is refused.
- Speech options given with a work folder were ignored in silence. They now prepare the clip again, or say that they could not.
- A number meant a line for `--hook`, `--drop` and `--zoom` but a time for `--overlay`. A number now means a line everywhere, and a time is written `12.5s`.
- With `--no-loudness` the rumble filter and the limiter still ran. Neither does now. The sound is still cut, joined with short fades and encoded again, and a mono recording is written as stereo at the same loudness, so its peak reads 3 dB lower.
- Rendering from a work folder after its clip had been replaced by a different file used the old analysis. It now says to prepare the clip again.
- A damaged work folder printed an error without naming the file.

## The tests kept with the code

- 96 unit tests for the cutting, caption, layout, drawing and face-detection logic. They need numpy, Pillow and onnxruntime.
- 20 end-to-end tests that build clips, run the real pipeline through ffmpeg and inspect the result. Among them: an off-centre speaker, steady noise cut as tightly as quiet, an overlay that shows only when scheduled, a clip used as an overlay, a clip with no face, a clip with no sound, pixels that are not square, folder names with `#` and `?`, three frame rates, sound longer and shorter than the picture, a title measured against the face in the finished frame, a check that fails when the title is missing and declines to pass what it cannot see, a choices file with several versions in one run, the setup check, and a spoken clip with a moved line, a dropped line, a vocabulary hint and the caption timing check.
- 36 tests for the research counts and repository rules.

Run them with `bash scripts/run_tests.sh` and `bash scripts/run_tests.sh --pipeline`. They are run by hand before a change is merged. Nothing runs them automatically. The spoken test is skipped, and says so, on a machine with no text-to-speech command.

## Not tested

- **Real footage of real people.** No video of a person has been run. The stand-ins are one still photograph and drawings. Moving speakers, glasses, hats, low light, two-camera cuts and shaky handheld shots are all untried.
- **Real voices.** All speech in these tests is computer-generated. A real speaker's ums are often left out of the transcript by the speech model, and an um it does not write down is not removed.
- **Music, traffic or other changing sound under the voice.** Only steady noise was tested, down to about 12 dB below the voice.
- **macOS and Windows.** Everything above ran on Linux.
- **HDR recordings.** The conversion to standard colour runs without error on a clip tagged as HDR. Whether the colours come out right on a real HDR recording has not been checked.
- **Languages other than English**, and right-to-left scripts, which are not laid out correctly.
- **Clips longer than five minutes.**
- **Python 3.10 to 3.12.** The code was run on 3.13 and checked by a tool for 3.9-compatible syntax.
- **How any of this affects views.** Nothing here measures that, and nothing here claims it.
