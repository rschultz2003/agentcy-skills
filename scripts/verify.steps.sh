# Verification steps for agentcy-skills. Read by scripts/verify.sh.
#
#   step NAME COMMAND...                  must pass
#   soft NAME COMMAND...                  reported, never blocks
#   skip NAME REASON                      cannot run here, and nothing needs it
#   needs_actions_check NAME WORKFLOW WHY must have passed on GitHub for this commit
#   changed PATH...                       true when this branch changes those paths
#   steps_end                             required last line
#
# Declare steps at the top level only (not in a pipeline or subshell).

step "ruff lint" bash scripts/run_ruff.sh
step "unit and hygiene tests" bash scripts/run_tests.sh

if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
  step "end-to-end pipeline tests" bash scripts/run_tests.sh --pipeline
else
  skip "end-to-end pipeline tests" "ffmpeg is not installed on this machine"
fi

steps_end
