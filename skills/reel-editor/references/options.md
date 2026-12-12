# Options and troubleshooting

Everything `reel.py` can do. Run any command with `--help` for the same list.

## Commands

| Command | What it does |
|---|---|
| `doctor [--fix]` | Checks ffmpeg, the Python packages, the bundled fonts and face detector, and the speech model, then runs a short test edit. `--fix` downloads the speech model if it is missing |
| `prepare CLIP` | Transcribes and analyses a clip and prints the transcript. Writes a work folder |
| `transcript WORK` | Prints the transcript of a prepared clip again |
| `fix WORK --replace "heard=>correct"` | Corrects misheard words. Repeat `--replace` for more |
| `render CLIP_OR_WORK [options]` | Makes the finished video and checks it. Prepares the clip first if that has not been done |
| `sheet VIDEO` | Saves one picture of six frames from across a finished video |
| `check VIDEO` | Runs the edit check on a finished video again |

## Render options

**What is said**

| Option | Default | Meaning |
|---|---|---|
| `--hook LINE` | none | The line to move to the very start: its number in the printed transcript, or its words. Always a whole sentence. Part of one is widened to the sentence, with a note |
| `--drop LINE` | none | What to cut: a line number (`4`), a range (`4-6`), or words, which may be part of a line. Repeat for more |
| `--keep-fillers` | off | Keep um, uh and ah. Fillers are only removed from English speech |
| `--max-pause SECONDS` | 0.45 | Pauses up to this long are left alone |
| `--pause SECONDS` | 0.25 | What a longer pause is shortened to. Lowered to stay under `--max-pause` when only that is set |

Pauses and fillers are cut from the moved opening line the same as from everything else. An um is removed when the speech model writes it down. One it does not hear stays, unless it stands alone between two pauses, in which case it goes with them.

**What is on screen**

| Option | Default | Meaning |
|---|---|---|
| `--title TEXT` | none | Title on screen from the first frame |
| `--title-seconds N` | 4 | How long the title stays, at least 1. 0 keeps it up for the whole video |
| `--style NAME` | clean | `clean`, `punch` or `boxed` (see below) |
| `--highlight` / `--no-highlight` | by style | Colour each word as it is spoken |
| `--no-captions` | off | Leave captions out |
| `--no-motion` | off | Captions appear without the small pop-in |
| `--font FILE` | bundled | A .ttf or .otf to use for titles and captions |
| `--overlay "FILE@PHRASE[@SECONDS][@card]"` | none | A picture or clip shown full frame while a phrase is spoken. In place of the phrase, a number is a line of the transcript (`chart.png@5`, `chart.png@5-6`) and a number ending in `s` is a time in the source clip (`chart.png@12.5s`), for clips with no speech. `@SECONDS` is how long it stays. `@card` floats it over the speaker instead |
| `--zoom PHRASE` | none | Punch in on the speaker while a phrase is spoken |
| `--punch-cuts` | off | Alternate a slight zoom on every cut |
| `--framing auto\|crop\|fit` | auto | `crop` fills the frame around the speaker. `fit` keeps the whole picture over a blurred copy of itself |

**Everything else**

| Option | Default | Meaning |
|---|---|---|
| `--variant "HOOK :: TITLE"` | none | Also render a version with this opening line and title. Either side may be left empty |
| `--out FILE` | `./CLIP-reel.mp4` | Where to save the video |
| `--work FOLDER` | `./reel-work/CLIP` | Where working files go |
| `--edit FILE.json` | none | Read choices from a file instead of flags. See below |
| `--listen` | off | After rendering, transcribe the result and measure how far each caption is from the moment its word is heard. It uses the same speech model, so it measures timing, not spelling. The largest gap is taken over words of four letters or more, because short words are timed too loosely to judge by |
| `--no-loudness` | off | Apply no gain, rumble filter or limiter, for sound that was already mixed. The sound is still cut and encoded again, and a mono recording is written as stereo at the same loudness, so its peak reads 3 dB lower |
| `--language CODE` | detected | Language of the speech, such as `en` |
| `--vocab "WORDS"` | none | Names and terms the speaker uses, to help spell them right the first time |
| `--model NAME` | small | Speech model size. `medium` is slower and more accurate |

**Choices in a file.** `--edit` takes a JSON file with the same names as the flags. Flags given as well are added on top. An overlay's `at` follows the same rule as the flag: words, a line number, or a time such as `"12.5s"`. `loudness` is a target such as `-16`, or `false` for no levelling.

```json
{
  "title": "Stop billing by the hour",
  "hook": 4,
  "drop": [1, 2, "so, yeah"],
  "style": "punch",
  "overlays": [{"file": "chart.png", "at": "three packages", "seconds": 3, "mode": "card"}],
  "zooms": ["that is a mistake"],
  "variants": [{"hook": 3, "title": "The pricing mistake freelancers make"}],
  "loudness": false
}
```

## The three looks

| Style | Captions | Title | Suits |
|---|---|---|---|
| `clean` | White, heavy, dark outline, up to three words | Dark text on a white box | Most talking videos. The safe choice |
| `punch` | Large capitals, each word turns yellow as it is said | Tall condensed capitals | High-energy delivery, strong claims |
| `boxed` | Dark text on a white rounded box, up to four words | White text on a dark box | Calm, explanatory or professional content |

In every look the title and the captions are drawn differently on purpose, so the title reads as a label and the captions as speech even when they sit close together.

The fonts are bundled with the skill (Montserrat, Archivo Black and Anton, all under the SIL Open Font License), so the look is the same on every machine. Emoji and symbols the fonts lack are left off the screen, with a note. Text in another script (Cyrillic in the `punch` title, Chinese, Japanese) is drawn in a font found on the machine that has every letter of it, and the check says so. If there is none, the check says that too.

Built and tested with English. Other languages written left to right should work when the speech model supports them, with fillers left in. Right-to-left scripts such as Arabic and Hebrew are not laid out correctly yet.

## Where things sit, and why

The finished frame is 1080 by 1920. Apps draw their own controls over the top 270 pixels and the bottom 340, so nothing is placed there.

- **Speaker.** A wide clip is cropped around the speaker's face, wherever in the frame they stand. With no face, more than one person, or a speaker who moves across the frame, the whole picture is kept over a blurred copy of itself. A clip that is already vertical is left as it is.
- **Title.** Above the speaker's head when it fits there at close to full size. Otherwise under the chin, with the captions moved down to make room. When neither is clear of the face, it is drawn at the top and the check says so. A title too long to fit the frame at all is refused, with a message.
- **Captions.** Under the chin, in the lower middle of the frame, never across the end of a sentence, never ending on a word like "the" or "to" when that can be avoided.
- **Overlays.** A tall picture or clip fills the frame. A wide one is shown whole, a little above centre, over a blurred copy of itself. With `@card` it floats over the speaker with rounded corners, centred on their face. Captions stay on top of all of them. An animated picture is shown as a still.

## What gets written

- The video, by default `CLIP-reel.mp4` in the current folder.
- `reel-work/CLIP/`: the extracted audio, the analysis, the transcript, and one folder per render holding its caption images, the edit plan and the check report. Safe to delete once the video is final. Deleting it means the next render transcribes again.

The source clip is only ever read.

## Troubleshooting

| What you see | What to do |
|---|---|
| `doctor` says the speech model is missing | Run `doctor --fix` once while online |
| `doctor` says ffmpeg is missing | macOS: `brew install ffmpeg`. Linux: `sudo apt-get install -y ffmpeg`. Windows: `winget install ffmpeg` |
| A package is missing | `python3 -m pip install pillow numpy onnxruntime faster-whisper`. If pip refuses to install system-wide, make a virtual environment first: `python3 -m venv ~/.reel-venv && ~/.reel-venv/bin/pip install pillow numpy onnxruntime faster-whisper`, then run `reel.py` with `~/.reel-venv/bin/python` |
| "is not said in this recording" | The `--hook` line was not found. Use its number from the transcript |
| "Could not find ... so nothing was dropped" | Same, for `--drop` |
| "The title is too long to fit on screen" or "does not fit on screen" | Shorten it, or use shorter words. Seven words or fewer is the aim |
| "something went wrong that this tool did not expect" | A bug. Run the same command with `REEL_DEBUG=1` in front and report what it prints |
| "was prepared by a different version" | Run `prepare` on the clip again |
| Captions misspell a name | `fix WORK --replace "wrong=>right"`, then render again. Or prepare again with `--vocab "Name, Term"` |
| The wrong person is framed | Two people are in shot. Use `--framing fit` |
| HDR clip looks washed out | This ffmpeg build cannot convert HDR. Install a full build, or record in standard colour |
| Sync line fails with `--listen` | Play the video once. If captions are late or early, report it with the clip's details |
| Speech options seem ignored | `--model`, `--language` and `--vocab` given to `render` prepare the clip again when they differ from last time, and an option you leave out keeps its earlier value. Corrections made with `fix` are kept where they still apply. Given a work folder whose clip has since moved, `render` says the options were not applied: run `prepare` on the clip instead |
| "could not be lifted out on its own" | The `--hook` line has no sound of its own, usually a stray word the speech model wrote inside a pause. Choose a longer line |
| "write a time as ..." | In `--overlay`, a plain number is a line. Add `s` for a time: `chart.png@12.5s` |
| "The title has no letters the fonts can draw" | The title was only emoji or symbols, so none was added. Use words |
| `python3` is not found on Windows | Use `python` or `py` in its place |
