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

Unit tests can also be run directly with Python's standard library:

```bash
python3 -m unittest discover -s tests -v
```
