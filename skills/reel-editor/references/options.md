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
| `--hook LINE` | none | A line from the transcript to move to the very start |
| `--drop LINE` | none | A line from the transcript to cut. Repeat for more |
| `--keep-fillers` | off | Keep um, uh and ah |
| `--max-pause SECONDS` | 0.45 | Pauses up to this long are left alone |
| `--pause SECONDS` | 0.25 | What a longer pause is shortened to |

**What is on screen**

| Option | Default | Meaning |
|---|---|---|
| `--title TEXT` | none | Title on screen from the first frame |
| `--title-seconds N` | 4 | How long the title stays. 0 keeps it up for the whole video |
| `--style NAME` | clean | `clean`, `punch` or `boxed` (see below) |
| `--highlight` / `--no-highlight` | by style | Colour each word as it is spoken |
| `--no-captions` | off | Leave captions out |
| `--no-motion` | off | Captions appear without the small pop-in |
| `--font FILE` | bundled | A .ttf or .otf to use for titles and captions |
| `--overlay "FILE@PHRASE[@SECONDS][@card or full]"` | none | A picture or clip shown while a phrase is spoken. A number instead of a phrase means seconds into the source clip |
| `--zoom PHRASE` | none | Punch in on the speaker while a phrase is spoken |
| `--punch-cuts` | off | Alternate a slight zoom on every cut |
| `--framing auto\|crop\|fit` | auto | `crop` fills the frame around the speaker. `fit` keeps the whole picture over a blurred copy of itself |

**Everything else**

| Option | Default | Meaning |
|---|---|---|
| `--variant "HOOK :: TITLE"` | none | Also render a version with this opening line and title. Either side may be left empty |
| `--out FILE` | `./CLIP-reel.mp4` | Where to save the video |
| `--work FOLDER` | `./reel-work/CLIP` | Where working files go |
| `--edit FILE.json` | none | Read choices from a file instead of flags (same names: `title`, `hook`, `drop`, `style`, `overlays`, `zooms`, `variants`) |
| `--listen` | off | After rendering, listen to the result with the speech model and confirm each caption matches what is heard |
| `--no-loudness` | off | Leave the volume as recorded instead of levelling to -14 LUFS |
| `--language CODE` | detected | Language of the speech, such as `en` |
| `--vocab "WORDS"` | none | Names and terms the speaker uses, to help spell them right the first time |
| `--model NAME` | small | Speech model size. `medium` is slower and more accurate |

## The three looks

| Style | Captions | Title | Suits |
|---|---|---|---|
| `clean` | White, heavy, dark outline, up to three words | Same family, heavier | Most talking videos. The safe choice |
| `punch` | Large capitals, each word turns yellow as it is said | Tall condensed capitals | High-energy delivery, strong claims |
| `boxed` | Dark text on a white rounded box, up to four words | White text on a dark box | Calm, explanatory or professional content |

The fonts are bundled with the skill (Montserrat, Archivo Black and Anton, all under the SIL Open Font License), so the look is the same on every machine. Text in a script those fonts do not cover falls back to a font found on the machine, and the check says so when none has the characters.

Built and tested with English. Other languages written left to right work when the speech model supports them. Right-to-left scripts such as Arabic and Hebrew are not laid out correctly yet.

## Where things sit, and why

The finished frame is 1080 by 1920. Apps draw their own controls over the top 270 pixels and the bottom 340, so nothing is placed there.

- **Speaker.** A wide clip is cropped around the speaker's face, wherever in the frame they stand. With no face, more than one person, or a speaker who moves across the frame, the whole picture is kept over a blurred copy of itself. A clip that is already vertical is left as it is.
- **Title.** Above the speaker's head when there is room. When the head is too high for that, under the chin, and the captions move down to make room. When neither fits, the check says so.
- **Captions.** Under the chin, in the lower middle of the frame, never across the end of a sentence, never ending on a word like "the" or "to" when that can be avoided.
- **Overlays.** A card is centred on the speaker's face so it covers the face fully rather than half of it. Captions stay on top.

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
| "is not said in this recording" | The `--hook` line was not found. Copy the line from the transcript |
| "Could not find ... so nothing was dropped" | Same, for `--drop` |
| "was prepared by a different version" | Run `prepare` on the clip again |
| Captions misspell a name | `fix WORK --replace "wrong=>right"`, then render again. Or prepare again with `--vocab "Name, Term"` |
| The wrong person is framed | Two people are in shot. Use `--framing fit` |
| HDR clip looks washed out | This ffmpeg build cannot convert HDR. Install a full build, or record in standard colour |
| Sync line fails with `--listen` | Play the video once. If captions are late or early, report it with the clip's details |
