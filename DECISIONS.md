# DECISIONS

Log of architectural and operational decisions made during execution, with one line of reasoning each.

## Version 1 (Dec 2026)

Kept as a record. Where a version 2 note below covers the same ground, the version 2 note is the one in force.

- **Local CI (`scripts/verify.sh` + `workflow_dispatch`-only workflow, required status `verify`)**: Owner's standing CI policy (13 Nov 2026) prohibits automatic GitHub Actions triggers across all repos; `scripts/verify.sh` runs the exact `Check` steps locally and posts the `verify` commit status, while `.github/workflows/check.yml` stays `workflow_dispatch`-only (easily reversed after publishing since Actions is free on public repos).
- **Drop `why_it_worked` column from `research/viral_videos.csv`**: The brief permits removing or renaming it; removing it avoids publishing causal commentary that contradicts the hit-vs-ordinary finding and removes vendor names and banned words inside commentary text.
- **Anonymize `research/hit_vs_ordinary.md` per-creator table without exact hit run times**: 19 of the 25 small-account hits have unique durations in the public `viral_videos.csv`, which would re-identify Creator A to Q; publish anonymized Creator A to Q ordered independently of CSV or follower order, showing control counts and directional position (longer than all, shorter than all, within range) rather than exact hit seconds.
- **Pillow PNG rendering plus single-encode ffmpeg filter graph in `reel-editor`**: Standard macOS Homebrew ffmpeg builds omit `drawtext` and `libass`/`subtitles`; rendering title and caption strips as RGBA PNGs via Pillow and compositing in one `-filter_complex_script` works across all standard ffmpeg installs with no multi-generation quality loss.
- **System font discovery with Pillow 10.1+ scalable default fallback**: Avoids bundling font binaries and font license complexity in v1; resolves `--font`, `REEL_EDITOR_FONT`, common OS sans-serif paths, `fc-match`, then `ImageFont.load_default(size=N)`, and records the resolved font in the scorecard.
- **Mathematical word-timestamp remapping after cuts instead of re-transcription**: Keeps `reel-editor` deterministic, offline, fast, and unit-testable without running Whisper twice per clip.
- **Static reframing with `--x-offset` and reference frame export**: `inspect_clip.py` exports sample frames so the calling agent or user can set `--x-offset` when needed; `reframe.py` uses a center-default static crop labelled "static crop, default, not measured".
- **Pre-download Whisper model in `setup.py` and enforce `local_files_only=True` in `transcribe.py`**: Guarantees zero network calls at edit time while printing the exact `setup.py` command if the local model cache is missing.
- **GitHub noreply email (`221308033+rschultz2003@users.noreply.github.com`) for repo commits**: Keeps personal email out of the public git history from the first commit.
- **Omit vendor-specific agent files (`CLAUDE.md`) from repo root**: Keeps the public repository vendor-agnostic and documents local `scripts/verify.sh` usage in `CONTRIBUTING.md`.
- **Defer GitHub branch protection until public launch (M4)**: GitHub Free returned HTTP 403 on branch protection while the repository is private; branch protection with the required `verify` check will be enabled immediately upon flipping the repository public in M4.
- **Add `(Korean, translated)` provenance tag on `banggububu` row in `research/viral_videos.csv`**: The row's `caption_style` states Korean while `hook_first_line` was already translated to English without the `(Korean, translated)` suffix used on the `kj_93` row; adding the label preserves translation provenance per `SPEC.md`.
- **Stop optional M5 timing-measurement probe under the `>1/3` no-login failure rule**: Free, no-login `yt-dlp` hit `6/6` Instagram login/rate-limit failures (`0/17` paired hits measured) and public embed pages exposed zero direct video URLs, so `skills/reel-editor/references/rulebook.md` remains unchanged with `default, not measured` timing labels.

## Version 2 rebuild (12 Dec 2026)

- **One entry point (`reel.py`) instead of eleven scripts**: An agent or a person runs one command per step and cannot run stages out of order or with mismatched files.
- **Captions and timings derived at render time, never stored**: Version 1 stored remapped caption times in `edl.json`, so editing the cut list left captions on screen for removed speech. With nothing stored there is nothing to drift.
- **Bundle fonts and a face detector** (reverses the version 1 decision to avoid bundling binaries): System font discovery made output differ by machine, and a centre crop cut off-centre speakers out of frame. Montserrat, Archivo Black and Anton (SIL Open Font License) and the YuNet detector (MIT, 233 KB) ship with the skill, licences beside them.
- **Run the face detector with onnxruntime directly**: onnxruntime is already a dependency of the speech package, so face detection adds no new install. The decoder was checked against OpenCV's own on the same images.
- **Adaptive pause detection from each clip's own noise floor**: A fixed -40 dB threshold found no pauses at all in a clip with ordinary room noise.
- **Settle word times into the sound they belong to before cutting**: The speech model stretches the first word after a silence back into that silence. Trusting those times left a filler in the audio and cut a real one-word sentence as if it were a breath.
- **Decode the source once and pick segments by frame and sample number**: One seeked input per segment reached 3.2 GB of memory at 66 cuts. A single pass holds at about 0.4 GB. A line moved to the front still uses its own seeked input, because taking it from the single pass would buffer everything before it.
- **Pass speech to the model as samples, not a file path**: The speech package's own file reader breaks with PyAV 19. Decoding with ffmpeg and handing over an array avoids it on every version.
- **A measured check instead of a scorecard of dataset counts**: The version 1 scorecard quoted research counts beside each line and reported a noisy clip as in range. The check now reports only what it measured in the finished file, and `--listen` transcribes the result to confirm captions against speech.
- **`hook-writer` has no script, no word cap and no numeric scores**: The 12-word cap came from how the research data was trimmed, not from a finding. Numeric scores looked like measurement. A skill that needs a checker script cannot be pasted into a chat.
- **Test media is drawn and synthesised in code**: A drawn presenter that the face detector recognises and shaped noise that behaves like speech let the end-to-end tests run with no recorded media in the repository.
- **End-to-end tests are a hard step in `verify` when ffmpeg is present**: They were a soft step that never blocked. The faults that mattered in version 1 were all end-to-end faults.
- **Recount blocks moved from the root README to `research/README.md`**: The root page is for someone deciding whether to install. The research keeps its own page, still verified byte for byte by the recount test.
- **Roadmap removed from the root README**: It listed skills that do not exist yet. They can return when there is something to install.
- **A moved opening line is always a whole sentence, and is tightened like the rest**: Moving half a sentence left the other half stranded next to a different line, and the moved line kept its own ums and pauses. Part of a sentence is widened to the sentence, with a note.
- **Lines can be named by their number in the printed transcript**: Matching a short phrase by its words picked the wrong "and". A number is exact.
- **Fillers are removed from English only**: "um" and "er" are real words in Portuguese, German and Dutch.
- **A character the fonts lack is left off rather than swapping the font**: One emoji moved a whole title into a fallback font with no Latin letters. Another script is drawn in a system font only when that font has every letter of the text.
- **A title that cannot fit the frame is refused**: The alternative was a wall of text over the speaker and a check that said look.
- **The title is drawn differently from the captions in every look**: In the first draft of the default look they were the same white outlined type, and under the chin they read as one block.
- **A wide picture takes the whole frame over a blurred copy of itself**: A card over the speaker covered the face and left the hair and neck showing around it. The card remains, on request.
- **ffmpeg runs inside the folder that holds its layer files**: A `#` or `?` in a user's folder name was read as part of a URL and broke every render with captions.
- **The check says when it could not check**: A missing working file was counted as a pass.
- **Caption timing reports the typical offset, the nine in ten figure and the largest, by name**: The first version called its 90th percentile the worst.
- **Output frame rate is the standard rate nearest the source**: A phone clip reported as 29.994 was written at 29.994, and 29.97 as 2997/100.
- **A number means a line everywhere, and a time is written `12.5s`**: `--overlay` read a bare number as seconds while `--hook`, `--drop` and `--zoom` read it as a line. One rule is easier to get right than two.
- **`--no-loudness` applies no gain, filter or limiter**: Someone who mixed their own sound does not want a rumble filter or a limiter either. The sound is still cut and encoded again.
- **An opening line with no sound of its own is left in place**: A stray word the speech model wrote inside a pause cannot be lifted out. Saying so beats moving nothing in silence.
