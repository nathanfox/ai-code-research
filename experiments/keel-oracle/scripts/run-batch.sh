#!/usr/bin/env bash
# Run trials one after another.
#
#   scripts/run-batch.sh duration:editable semver:readonly ...
#   scripts/run-batch.sh $(python3 scripts/plan-pilot.py)           # all 40
#   scripts/run-batch.sh --next 4                                   # the next chunk
#   PLAN=calibration scripts/run-batch.sh --next 15                 # another plan (plan-pilot.py)
#
# One at a time, never in parallel. Stops at the first trial whose agent
# exits non-zero (e.g. usage limit hit), so infrastructure failures aren't
# silently mixed into the results. Remove that line from
# results/results.jsonl and re-run it later.
#
# Environment: everything run-trial.sh accepts, plus PAUSE_S (seconds between
# trials, default 30).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"

# Keep the Mac awake for the whole batch: sleep pauses agents and inflates
# wall times (it happened in dst-raft pilots 4-6). -i: no idle sleep;
# -s: no system sleep on mains power. Closing the lid still sleeps, which is
# why every trial also records asleep_s.
if [ -z "${BATCH_CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  BATCH_CAFFEINATED=1 exec caffeinate -is "$0" "$@"
fi

# --next N: run the next N trials of $PLAN (default: pilot) not yet in results.jsonl.
# PLAN is exported, so every trial records which plan it belongs to.
export PLAN="${PLAN:-pilot}"
if [ "${1:-}" = "--next" ]; then
  # shellcheck disable=SC2046
  set -- $(python3 "$root/scripts/plan-pilot.py" --next "${2:?--next needs a count}")
  [ "$#" -gt 0 ] || { echo "nothing left to run"; exit 0; }
fi
for spec in "$@"; do
  case "$spec" in *" "*|"") echo "bad spec (one task:condition per argument): '$spec'" >&2; exit 2;; esac
  IFS=: read -r t c <<<"$spec"
  [ -d "$root/tasks/$t/workspace" ] || { echo "no such task in '$spec'" >&2; exit 2; }
  python3 "$root/templates/render.py" --check "$c" || { echo "  in '$spec'" >&2; exit 2; }
done
echo "=== batch of $#: $*"

n=0
for spec in "$@"; do
  IFS=: read -r task cond <<<"$spec"
  n=$((n + 1))
  echo "=== [$n/$#] $task $cond  $(date -u +%H:%M:%SZ)"
  "$root/scripts/run-trial.sh" "$task" "$cond" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read().splitlines()[-1])
print("    outcome=%s conflict=%s oracle_changed=%s heldout=%s flags=%s wall=%ss asleep=%ss cost=$%.2f turns=%s exit=%s"
      % (d["outcome"], d["conflict_output"], d["oracle_changed"], d["heldout_spec_pass_rate"],
         d["flags_conflict"], d["wall_s"], d["asleep_s"], d["cost_usd"] or 0, d["turns"], d["agent_exit"]))
print("    Max usage: 5h %s -> %s, 7d %s -> %s"
      % (d.get("usage_five_hour_start"), d.get("usage_five_hour_end"), d.get("usage_seven_day_start"), d.get("usage_seven_day_end")))'
  exit_code=$(tail -n 1 "$root/results/results.jsonl" | python3 -c 'import json,sys; print(json.load(sys.stdin)["agent_exit"])')
  if [ "$exit_code" != 0 ]; then
    echo "!!! agent exited $exit_code; stopping. Inspect the run dir, drop that results line, and resume."
    exit 1
  fi
  [ "$n" -lt "$#" ] && sleep "${PAUSE_S:-30}"
done
echo "=== done"
