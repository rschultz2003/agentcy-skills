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
step "unit and hygiene tests" python3 -B -m unittest discover -s tests -t . -p "test_*.py" -v

if [ -f tests/pipeline/e2e_pipeline.py ]; then
  soft "synthetic pipeline test" python3 -B -m unittest tests/pipeline/e2e_pipeline.py -v
else
  skip "synthetic pipeline test" "pipeline tests not added yet"
fi

steps_end
