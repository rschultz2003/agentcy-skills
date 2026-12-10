---
name: reel-editor
description: Turn raw talking footage into a finished 9:16 vertical video with the baseline edit and scorecard shared by small-account breakout videos.
---

# Reel Editor

Turn a raw talking clip into a finished 1080x1920 vertical video with a frame-1 title, burned-in captions, optional user overlays, and a baseline edit scorecard. All heavy work runs locally through scripts in `scripts/` so any agent produces the same result with zero network calls at edit time.

## Rules Before You Start

- Never overwrite the source video. Always write outputs to a new path.
- Never render video before `edl.json` exists. Let the user inspect or edit `edl.json` by hand whenever they want adjustments.
- Ask the user for the video format only if it is not obvious from `inspect_clip.py` output (see `references/formats.md`).
- If the user has not supplied overlays or b-roll, ask once for 2 or 3 images or clips. If they decline, proceed without overlays.
- Hook move stays off unless the user supplies a spoken `--hook-line` or a `--hook-json` handoff file from `hook-writer`.
- Load `references/rulebook.md` when explaining defaults or dataset counts, and `references/formats.md` when adapting to a specific format.

## Workspace Setup

Create a working folder outside the source file path (for example `work/<clip_name>/`) to hold intermediate JSON specs and rendered PNG layers. Keep all paths relative to the skill directory (`<SKILL_DIR>`).

## Step-by-Step Pipeline

Run each script in order. Every stage also supports standalone flags so a user can rerun a single step by itself.

### 1. Check dependencies (one-time per machine)

```bash
python3 <SKILL_DIR>/scripts/setup.py --check
```

If anything is missing, print the exact install command reported by `setup.py`. To pre-cache the local Whisper model for offline transcription, run once:

```bash
python3 <SKILL_DIR>/scripts/setup.py --download-model --model small
```

### 2. Inspect the source clip

```bash
python3 <SKILL_DIR>/scripts/inspect_clip.py <SOURCE_VIDEO> \
  --out <WORK_DIR>/inspect.json \
  --export-frames <WORK_DIR>/frames
```

Read `inspect.json` for duration, rotation-aware display width/height, orientation, fps, and audio presence. Check the exported frames if the speaker sits off-center so you can pass `--x-offset` (0.0 left to 1.0 right, default 0.5). Ask the user for the video format only if it is not obvious.

### 3. Transcribe locally (offline only)

```bash
python3 <SKILL_DIR>/scripts/transcribe.py <SOURCE_VIDEO> \
  --out <WORK_DIR>/transcript.json \
  --model small
```

This extracts 16kHz mono audio to a temp directory and runs local speech transcription with `local_files_only=True`. If the model is not cached, run the `setup.py --download-model` command it prints.

### 4. Plan the edit (`edl.json`)

Ask once for 2 or 3 overlay images or clips if none were given; continue without them if declined. Then generate `edl.json` before any rendering:

```bash
python3 <SKILL_DIR>/scripts/plan_edit.py \
  --video <SOURCE_VIDEO> \
  --transcript <WORK_DIR>/transcript.json \
  --inspect <WORK_DIR>/inspect.json \
  --title "<OPENING TITLE>" \
  --out <WORK_DIR>/edl.json
```

Useful optional flags on `plan_edit.py`:

- `--hook-line "<SPOKEN LINE>"` or `--hook-json <HOOK_HANDOFF.json>`: move a chosen opening line to the start (off by default).
- `--caption-style plain` (default, 43 of 81) or `--caption-style highlight` (word-by-word, 21 of 81).
- `--caption-words 3` (default, approximate from frame samples), or `--no-captions`.
- `--no-title` or `--title-duration <SECONDS>`.
- `--overlays PATH@START:END ...` and `--zoom-lines START:END ...`.
- `--max-pause 0.4` (default, not measured), `--silence-db -40`, `--x-offset 0.5`.

Note any duration warning printed by `plan_edit.py` (target 45 to 90s, median 65s). Never force cuts to hit a length target. Pause here if the user wants to edit `edl.json` by hand.

### 5. Prepare cut spec

```bash
python3 <SKILL_DIR>/scripts/cut.py --edl <WORK_DIR>/edl.json --work-dir <WORK_DIR>
```

Standalone option: pass `--out <CUT_VIDEO>` instead of `--work-dir` to export a cut-only video.

### 6. Prepare 9:16 reframe spec

```bash
python3 <SKILL_DIR>/scripts/reframe.py --edl <WORK_DIR>/edl.json --work-dir <WORK_DIR>
```

Standalone option: pass `--in <VIDEO> --out <REFRAMED_VIDEO> [--x-offset 0.5]`.

### 7. Render frame-1 title layer

```bash
python3 <SKILL_DIR>/scripts/title.py --edl <WORK_DIR>/edl.json --work-dir <WORK_DIR>
```

Renders a transparent 1080x1920 RGBA PNG (`title.png`) visible from frame 1 using Pillow. Pass `--font <PATH>` to override system font discovery, or `--in` and `--out` for standalone burn-in.

### 8. Render caption strip layers

```bash
python3 <SKILL_DIR>/scripts/captions.py --edl <WORK_DIR>/edl.json --work-dir <WORK_DIR>
```

Generates lower-middle RGBA caption strip PNGs plus `captions.ffconcat` from the mathematically remapped timestamps in `edl.json`. Pass `--in` and `--out` for standalone burn-in.

### 9. Prepare user overlays

```bash
python3 <SKILL_DIR>/scripts/overlays.py --edl <WORK_DIR>/edl.json --work-dir <WORK_DIR>
```

Validates user-supplied image or clip overlays (or records an empty overlay list if none were provided). Pass `--overlay PATH@START:END` to add extras or `--in`/`--out` for standalone compositing.

### 10. Single-encode render

```bash
python3 <SKILL_DIR>/scripts/render.py \
  --edl <WORK_DIR>/edl.json \
  --work-dir <WORK_DIR> \
  --out <FINAL_VIDEO>
```

Combines cuts, VFR normalization, 9:16 crop, optional punch-in zooms, overlays, frame-1 title, and captions in one ffmpeg `-filter_complex_script` encode (`libx264`, `yuv420p`, `aac`, `+faststart`) and writes `<FINAL_VIDEO>.manifest.json`.

### 11. Score the output

```bash
python3 <SKILL_DIR>/scripts/score.py <FINAL_VIDEO> --source <SOURCE_VIDEO>
```

Re-inspects the exported file (dimensions, audio, silence reduction, pause stats, and pixel verification of frame-1 title and caption cues/gaps via the render manifest) and prints the baseline scorecard. Share the full scorecard verbatim, including its closing disclaimer line, with the user.
