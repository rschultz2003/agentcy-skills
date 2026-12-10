#!/usr/bin/env bash
# verify.sh: the local verification gate that replaces GitHub Actions CI.
# VERIFY_SH_VERSION=9
#
# The same file in every repo: copy it unchanged from the canonical copy in the
# private repo rschultz2003/dev-standards (ci/verify.sh; local clone
# ~/Developer/dev-standards). ci/check-conformance.py there compares hashes.
# Only scripts/verify.steps.sh differs per repo.
#
#   bash scripts/verify.sh                 verify HEAD, post the `verify` status
#   bash scripts/verify.sh --no-status     verify the working tree, post nothing
#   bash scripts/verify.sh --run CMD...    run CMD under the machine lock only
#                                          (any heavy command: tests, a build)
#
# What a run does
#   1. Takes the machine-wide heavy-work lock: a kernel flock held by this shell
#      only (children do not inherit the fd), released by the kernel however the
#      process ends. A verify or --run started by a step of the run holding the
#      lock reuses it (matched by a per-run token), instead of waiting on itself.
#   2. Reads scripts/verify.steps.sh in a SEPARATE bash process whose only output
#      is a list of declarations (step / soft / skip / needs_actions_check). The
#      steps file never runs inside this script, so it cannot change how the run
#      is counted. A mistake in it (unknown command, early return or exit, a step
#      declared in a pipeline or subshell, an empty step name, `steps_end` missing
#      or not on the file's last line) makes the run an error, never a pass.
#   3. Fails unless HEAD contains the default branch as it was on the remote when
#      the run was queued (fetched before waiting for the lock, so a merge that
#      lands during the wait does not fail a run that was up to date).
#   4. Runs each step in a fresh `bash -c`, in order, each with its own log, and
#      keeps going after a failure so one run reports everything that is wrong.
#   5. Posts `verify` on HEAD (pending, then success / failure / error), only
#      when the checkout is exactly HEAD (see tree_problem), checked after taking
#      the lock and again at the end.
#
# Threat model: honest mistakes by people and agents. A steps file written to
# fool this script on purpose is out of scope (review catches that).
#
# Exit: 0 passed, 1 failed or error, 2 usage or setup problem, 3 passed but the
# status could not be posted.

set -o pipefail

MODE=verify
POST_STATUS=1
case "${1:-}" in
  --no-status) POST_STATUS=0; shift ;;
  --run) MODE=run; POST_STATUS=0; shift
         [ "$#" -gt 0 ] || { echo "verify: --run needs a command" >&2; exit 2; } ;;
  -h|--help) sed -n '2,38p' "$0"; exit 0 ;;
  "") ;;
  *) echo "verify: unknown argument: $1" >&2; exit 2 ;;
esac
if [ "$MODE" = verify ] && [ "$#" -gt 0 ]; then echo "verify: unexpected argument: $1" >&2; exit 2; fi

# ---- the machine-wide lock --------------------------------------------------
LOCK_DIR=${VERIFY_LOCK_DIR:-/private/tmp/claude-$(id -u)}
[ -d "$LOCK_DIR" ] || mkdir -p "$LOCK_DIR" 2>/dev/null || { echo "verify: cannot create $LOCK_DIR" >&2; exit 2; }
LOCK_FILE="$LOCK_DIR/machine-heavy-work.lock"
LOCK_WHAT="$(basename "$PWD")"
try_lock() {
  if command -v flock >/dev/null 2>&1; then
    flock -n 9
  else
    /usr/bin/perl -e 'use Fcntl ":flock"; open(my $f, ">&=", 9) or exit 2; flock($f, LOCK_EX|LOCK_NB) ? exit 0 : exit 1'
  fi
}
holder_token() { sed -n 's/^token //p' "$LOCK_FILE.what" 2>/dev/null; }
holder_pid()   { sed -n 's/^pid //p' "$LOCK_FILE.what" 2>/dev/null; }
take_lock() {
  # Nested call from a step of the run that holds the lock: reuse it.
  if [ -n "${VERIFY_LOCK_TOKEN:-}" ] && [ "$VERIFY_LOCK_TOKEN" = "$(holder_token)" ] &&
     kill -0 "$(holder_pid)" 2>/dev/null; then
    return 0
  fi
  exec 9>>"$LOCK_FILE" || { echo "verify: cannot open $LOCK_FILE" >&2; exit 2; }
  # First come, first served: each waiter holds a ticket named by the time it
  # started waiting, and only the oldest live ticket tries for the lock.
  # Tickets of dead processes are cleared, so a crash cannot block the queue.
  local queue="$LOCK_FILE.queue"
  mkdir -p "$queue" 2>/dev/null
  TICKET="$queue/$(date +%s)-$(printf '%08d' "$$")"
  echo "$$" > "$TICKET"
  local waited=0 max=${VERIFY_WAIT_SECONDS:-43200}
  while :; do
    local t oldest=""
    for t in $(ls "$queue" 2>/dev/null | sort); do
      if kill -0 "$(cat "$queue/$t" 2>/dev/null)" 2>/dev/null; then oldest="$queue/$t"; break; fi
      rm -f "$queue/$t"
    done
    if [ "$oldest" = "$TICKET" ] && try_lock; then break; fi
    if [ "$waited" -ge "$max" ]; then
      rm -f "$TICKET"
      echo "verify: gave up after ${max}s waiting for the machine lock ($(sed -n 's/^what //p' "$LOCK_FILE.what" 2>/dev/null))" >&2
      exit 2
    fi
    [ $((waited % 300)) = 0 ] && echo "verify: waiting for the machine lock, held by: $(sed -n 's/^what //p' "$LOCK_FILE.what" 2>/dev/null)" >&2
    sleep 15
    waited=$((waited + 15))
  done
  rm -f "$TICKET"; TICKET=""
  VERIFY_LOCK_TOKEN="$$-$(date +%s)-$RANDOM$RANDOM"
  export VERIFY_LOCK_TOKEN
  printf 'what %s (%s, since %s)\npid %s\ntoken %s\n' "$LOCK_WHAT" "$MODE" "$(date '+%H:%M:%S')" "$$" "$VERIFY_LOCK_TOKEN" > "$LOCK_FILE.what"
}

if [ "$MODE" = run ]; then
  # verify.sh takes the lock itself, so wrapping it in --run is never needed.
  # A copy older than v4 does not know how to reuse the lock its own parent
  # holds, and waits on this run until it gives up (25 Nov: a BARE v3 copy
  # wrapped this way blocked the machine for 2 hours). Refuse it up front.
  for a in "$@"; do
    case "$a" in
      */verify.sh|verify.sh)
        echo "verify: --run does not wrap verify.sh; it takes the lock itself. Run it directly: bash scripts/verify.sh" >&2
        exit 2 ;;
    esac
  done
  trap '[ -n "${TICKET:-}" ] && rm -f "$TICKET"' EXIT
  trap 'exit 130' INT TERM HUP
  take_lock
  "$@" 9>&-
  exit $?
fi

# ---- identity of what is being verified -------------------------------------
ROOT=$(git rev-parse --show-toplevel) || exit 2
cd "$ROOT" || exit 2
SHA=$(git rev-parse HEAD) || exit 2
SHORT=$(printf '%s' "$SHA" | cut -c1-8)
CONTEXT=${VERIFY_CONTEXT:-verify}
REPO_NAME=$(basename "$ROOT")
LOCK_WHAT="$REPO_NAME $SHORT"

ORIGIN_HEAD=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##')
if [ "$POST_STATUS" = 1 ]; then DEFAULT_BRANCH=$ORIGIN_HEAD; else DEFAULT_BRANCH=${VERIFY_BASE:-$ORIGIN_HEAD}; fi
[ -n "$DEFAULT_BRANCH" ] || DEFAULT_BRANCH=main
BASE_REF="refs/remotes/origin/$DEFAULT_BRANCH"

# Prints why the checkout is not exactly HEAD, or nothing. Exactly HEAD: no
# change to tracked files (including ones hidden with --skip-worktree or
# --assume-unchanged), nothing staged, and no untracked file outside .gitignore
# (.git/info/exclude and global excludes do not count as ignored here).
tree_problem() {
  if [ "$(git rev-parse HEAD)" != "$SHA" ]; then echo "HEAD moved"; return; fi
  if git ls-files -v | grep -qE '^([a-z]|S) '; then echo "a tracked file is marked skip-worktree or assume-unchanged"; return; fi
  if ! git diff --quiet HEAD -- || ! git diff --cached --quiet; then echo "tracked files have changes"; return; fi
  local extra
  extra=$(git ls-files --others --exclude-per-directory=.gitignore | head -3 | tr '\n' ' ')
  if [ -n "$extra" ]; then echo "untracked files: $extra"; return; fi
}

why_no_status=""
SLUG=""
remote_slug() { # remote -> owner/repo from its configured URL; fails closed on other forms
  git config --get "remote.$1.url" 2>/dev/null |
    sed -E 's#^(git@[^:]+:|ssh://git@[^/]+/|ssh://[^/]+/|https?://[^/]+/)##; s#/$##; s#\.git$##' |
    grep -E '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$'
}
if [ "$POST_STATUS" = 1 ]; then
  p=$(tree_problem)
  if [ -n "$p" ]; then
    why_no_status="the checkout is not exactly HEAD ($p)"
  elif [ -z "$(git branch -r --contains "$SHA" 2>/dev/null | grep -E '^ *origin/')" ]; then
    why_no_status="HEAD $SHORT is not on any origin branch (push first)"
  else
    SLUG=$(remote_slug origin)
    if ! command -v gh >/dev/null 2>&1; then why_no_status="the gh CLI is not installed"
    elif [ -z "$SLUG" ]; then why_no_status="could not read owner/repo from origin's URL"
    fi
  fi
  [ -n "$why_no_status" ] && POST_STATUS=0
fi

STARTED=0
FINISHED=0
post_status() { # state description; non-zero if the post failed
  [ "$POST_STATUS" = 1 ] || return 0
  local d
  d=$(printf '%s' "$2" | cut -c1-139)
  gh api "repos/$SLUG/statuses/$SHA" -f state="$1" -f context="$CONTEXT" -f description="$d" >/dev/null 2>&1 9>&- && return 0
  echo "verify: could not post the '$1' status to $SLUG" >&2
  return 1
}
on_exit() {
  local code=$?
  if [ "$FINISHED" = 0 ]; then
    # Only a run that has started may post an error: a run killed while waiting
    # for the lock must not overwrite an earlier result on the same commit.
    [ "$STARTED" = 1 ] && post_status error "verify stopped before it finished"
    [ "$code" = 0 ] && code=1
  fi
  [ -n "${BASE_FETCH_LOG:-}" ] && rm -f "$BASE_FETCH_LOG"
  [ -n "${TICKET:-}" ] && rm -f "$TICKET"
  exit "$code"
}
trap on_exit EXIT
trap 'exit 130' INT TERM HUP

# Snapshot the default branch now, before the (possibly long) wait for the lock.
BASE_FETCH_LOG=$(mktemp "$LOCK_DIR/verify-fetch.XXXXXX") || exit 2
if git fetch -q origin "+refs/heads/$DEFAULT_BRANCH:$BASE_REF" >"$BASE_FETCH_LOG" 2>&1 9>&-; then
  BASE_SHA=$(git rev-parse --verify -q "$BASE_REF")
else
  BASE_SHA=""
fi

take_lock

if [ "$POST_STATUS" = 1 ]; then
  p=$(tree_problem)
  if [ -n "$p" ]; then echo "verify: the checkout changed while waiting for the lock ($p); nothing posted" >&2; exit 1; fi
fi

LOG_DIR="$LOCK_DIR/verify-logs/$REPO_NAME-$SHORT"
rm -rf "$LOG_DIR"
mkdir -p "$LOG_DIR" || exit 2
DECL="$LOG_DIR/declarations"
DECL_ERR="$LOG_DIR/declaration-errors"

# ---- read the declarations in a separate process ----------------------------
STEPS_FILE="$ROOT/scripts/verify.steps.sh"
[ -f "$STEPS_FILE" ] || { echo "verify: $STEPS_FILE is missing" >&2; exit 2; }
END_LINE=$(awk '/^[[:space:]]*steps_end[[:space:]]*$/ { n = NR } END { print n + 0 }' "$STEPS_FILE")
LAST_LINE=$(awk 'NF && $1 !~ /^#/ { n = NR } END { print n + 0 }' "$STEPS_FILE")

# The declaring process. Field separator 0x1f (unit separator); a name may not
# be empty or contain it, a tab or a newline. Its stdout is the declarations;
# anything on its stderr (an error from a subshell or pipeline) makes the run an error.
DECLARER='
set -e -o pipefail
US=$(printf "\037")
_err() { echo "$*" >&2; exit 3; }
_decl() {
  [ "${BASH_SUBSHELL:-0}" = 0 ] || _err "step \"$2\" was declared inside a pipeline or subshell"
  local kind=$1 name=$2; shift 2
  [ -n "$name" ] || _err "a step has an empty name"
  case "$name" in *"$US"*|*"	"*|*"
"*) _err "step name has a control character: $name" ;; esac
  [ "$#" -gt 0 ] || _err "step \"$name\" has no command"
  printf "%s%s%s%s%s\n" "$kind" "$US" "$name" "$US" "$(printf "%q " "$@")"
}
step() { _decl step "$@"; }
soft() { _decl soft "$@"; }
skip() { _decl skip "$1" "${2:-no reason given}"; }
needs_actions_check() { [ "$#" -ge 3 ] || _err "needs_actions_check needs CHECK_NAME WORKFLOW_FILE WHY"; _decl actions "$@"; }
changed() { local mb; mb=$(git merge-base "$BASE_REF" HEAD 2>/dev/null) || return 0; [ -n "$(git diff --name-only "$mb" HEAD -- "$@")" ]; }
steps_end() {
  [ "${BASH_SUBSHELL:-0}" = 0 ] && [ "${BASH_LINENO[0]}" = "$END_LINE" ] && [ "$END_LINE" = "$LAST_LINE" ] ||
    _err "steps_end must be alone on the last line of scripts/verify.steps.sh"
  printf "END%s\n" "$US"
}
. "$1"
'
BASE_REF="$BASE_REF" END_LINE="$END_LINE" LAST_LINE="$LAST_LINE" \
  bash -c "$DECLARER" verify-steps "$STEPS_FILE" > "$DECL" 2> "$DECL_ERR" < /dev/null 9>&-
decl_code=$?
US=$(printf '\037')
last=$(tail -n 1 "$DECL")
n_end=$(grep -c "^END$US\$" "$DECL")
if [ "$decl_code" != 0 ] || [ -s "$DECL_ERR" ] || [ "$last" != "END$US" ] || [ "$n_end" != 1 ]; then
  echo "verify: scripts/verify.steps.sh is malformed:" >&2
  if [ -s "$DECL_ERR" ]; then cat "$DECL_ERR" >&2; else echo "  it did not reach steps_end on its last line (exit $decl_code)" >&2; fi
  FINISHED=1
  post_status error "scripts/verify.steps.sh is malformed"
  exit 1
fi

# ---- run ---------------------------------------------------------------------
echo "verify: $REPO_NAME at $SHORT (verify.sh v8)"
if [ "$POST_STATUS" = 1 ]; then
  STARTED=1
  post_status pending "verify is running locally"
elif [ -n "$why_no_status" ]; then
  echo "verify: no status will be posted: $why_no_status"
fi

T_START=$(date +%s)
n_pass=0
n_block=0
failed=""
soft_failed=""
skipped=""
add_fail() { failed="$failed${failed:+, }$1"; }

log="$LOG_DIR/00-up-to-date.log"
mv "$BASE_FETCH_LOG" "$log" 2>/dev/null; BASE_FETCH_LOG=""
n_block=$((n_block + 1))
printf '  %-36s ' "up to date with $DEFAULT_BRANCH"
if [ -z "$BASE_SHA" ]; then
  echo "FAIL  could not fetch origin/$DEFAULT_BRANCH"; add_fail "up to date with $DEFAULT_BRANCH"
elif git merge-base --is-ancestor "$BASE_SHA" HEAD; then
  echo "ok    (origin/$DEFAULT_BRANCH at $(printf '%s' "$BASE_SHA" | cut -c1-8) when queued)"; n_pass=$((n_pass + 1))
else
  echo "FAIL  merge origin/$DEFAULT_BRANCH into this branch first"; add_fail "up to date with $DEFAULT_BRANCH"
fi

actions_passed() { # CHECK_NAME: the latest completed run of that check on SHA succeeded
  [ -n "$SLUG" ] || return 1
  local c
  c=$(gh api -X GET "repos/$SLUG/commits/$SHA/check-runs" -f check_name="$1" -f filter=latest -f per_page=100 \
        -q '[.check_runs[] | select(.status=="completed")] | sort_by(.completed_at) | last | .conclusion' 2>/dev/null 9>&-)
  [ "$c" = success ]
}

i=0
while IFS="$US" read -r kind name cmd <&3; do
  [ "$kind" = END ] && break
  i=$((i + 1))
  if [ -z "$name" ] || [ -z "$cmd" ]; then
    n_block=$((n_block + 1)); add_fail "declaration $i"; echo "  declaration $i is incomplete: FAIL"; continue
  fi
  slug=$(printf '%s' "$name" | tr -c 'A-Za-z0-9' '-' | tr -s '-')
  log="$LOG_DIR/$(printf '%02d' "$i")-$slug.log"
  case "$kind" in
    step|soft)
      [ "$kind" = step ] && n_block=$((n_block + 1))
      t0=$(date +%s)
      printf '  %-36s ' "$name"
      bash -c "$cmd" >"$log" 2>&1 </dev/null 9>&-
      code=$?
      if [ "$code" = 0 ]; then
        n_pass=$((n_pass + 1)); echo "ok    $(( $(date +%s) - t0 ))s"
      elif [ "$kind" = step ]; then
        add_fail "$name"; echo "FAIL  exit $code  $log"
      else
        soft_failed="$soft_failed${soft_failed:+, }$name"; echo "warn  exit $code (not blocking)  $log"
      fi ;;
    skip)
      eval "set -- $cmd"
      printf '  %-36s skip  %s\n' "$name" "$1"
      skipped="$skipped${skipped:+, }$name" ;;
    actions)
      eval "set -- $cmd"   # WORKFLOW_FILE WHY
      n_block=$((n_block + 1))
      printf '  %-36s ' "$name (GitHub)"
      if actions_passed "$name"; then
        n_pass=$((n_pass + 1)); echo "ok    ($name passed on GitHub for this commit)"
      else
        add_fail "$name (GitHub)"
        echo "FAIL  $2. Run: gh workflow run $1 --ref <this branch>, wait for it, then verify again"
      fi ;;
    *) n_block=$((n_block + 1)); add_fail "unknown declaration"; echo "  unknown declaration kind '$kind': FAIL" ;;
  esac
done 3< "$DECL"

# (Kept simple: Semgrep cannot parse a parenthesised group inside $(( )).)
ELAPSED=$(( $(date +%s) - T_START + 30 ))
MINS=$(( ELAPSED / 60 ))
[ -n "$skipped" ] && echo "verify: skipped: $skipped"
[ -n "$soft_failed" ] && echo "verify: failed but not blocking: $soft_failed"

if [ "$POST_STATUS" = 1 ]; then
  p=$(tree_problem)
  if [ -n "$p" ]; then
    FINISHED=1
    post_status error "the checkout changed while verify was running"
    echo "verify: the checkout changed during the run ($p); result discarded" >&2
    exit 1
  fi
fi

FINISHED=1
if [ "$n_block" -le 1 ]; then
  post_status error "no blocking steps ran"
  echo "verify: no blocking steps ran" >&2
  exit 1
fi
if [ -n "$failed" ]; then
  post_status failure "failed: $failed"
  echo "verify: FAILED at $SHORT: $failed (logs: $LOG_DIR)"
  exit 1
fi
desc="$n_pass checks passed in ${MINS}m on the owner's machine"
[ -n "$skipped" ] && desc="$desc; skipped: $skipped"
echo "verify: PASSED at $SHORT ($desc)"
if [ "$POST_STATUS" = 1 ]; then
  post_status success "$desc" || exit 3
  echo "verify: posted $CONTEXT=success on $SLUG@$SHORT"
fi
exit 0
