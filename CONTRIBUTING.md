# Contributing to agentcy-skills

## Scope and principles

- Keep every skill vendor-agnostic. Do not reference model names, vendor-specific tool names, or specific agent products inside `skills/`.
- Keep everything free to run locally on a standard laptop. Do not introduce paid APIs, scrapers, or paid services.
- Never fabricate counts, benchmarks, testimonials, or measured timings. Label heuristics and defaults explicitly.
- Follow the claims policy in `SPEC.md`: describe observed counts and shared baselines, never causal viral claims or guaranteed outcomes.
- Do not use em dashes anywhere in code comments, documentation, commit messages, or pull request titles.

## Privacy and media policy

- Never commit third-party media (video clips, frames, thumbnails, audio files, or full transcripts) to the repository or its git history.
- Never commit `ordinary_videos.csv` or `tiktok_controls.csv`.
- Any `.env*` pattern in `.gitignore` must retain `!.env.example`.

## Creator removal requests

`research/viral_videos.csv` lists only public posts with public counts. If you are a creator listed in the dataset and want your row removed:

1. Open a GitHub issue in this repository with the URL or handle to remove, or
2. Email `reuben@theagentcy.io` with the URL or handle.

The row will be removed promptly and the derived summary counts regenerated.

## Running checks locally

Checks run locally via `scripts/verify.sh` (GitHub Actions workflows are `workflow_dispatch`-only and do not run automatically on push or pull request). External pull requests receive their `verify` status once the maintainer runs the check locally.

```bash
# Check working tree without posting a GitHub status
bash scripts/verify.sh --no-status

# Verify pushed HEAD and post the verify commit status (maintainer)
bash scripts/verify.sh
```

The tests can also be run on their own:

```bash
bash scripts/run_tests.sh              # unit and hygiene tests
bash scripts/run_tests.sh --pipeline   # end-to-end tests, need ffmpeg
```

`scripts/verify.sh` is the maintainer's gate and is written for macOS. On Linux, run the two commands above and `bash scripts/run_ruff.sh` instead, or set `VERIFY_LOCK_DIR` to a folder you can write to.

The `reel-editor` tests need `numpy`, `pillow` and `onnxruntime`. If your `python3` does not have them, `run_tests.sh` builds a small virtual environment in the temp folder once and reuses it. A missing dependency fails the run on purpose: a skipped test would look like a pass. The one exception is the spoken end-to-end test, which needs a text-to-speech command (`espeak-ng`, the macOS `say`, or `piper`) and the speech model, and prints why it was skipped when either is missing.

The end-to-end tests build every clip they use from a drawn presenter and shaped noise (`tests/reel_fixtures.py`). Keep it that way. A test that needs a recorded clip cannot be committed.

`python3 scripts/make_demo.py` regenerates the pictures in the README from a real run of the editor. Run it after changing how the output looks.
