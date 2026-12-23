#!/usr/bin/env bash
# Run trials one after another (ported from keel-oracle).
#
#   scripts/run-batch.sh duration:ts semver:mb-bare ...
#   scripts/run-batch.sh --next 3                    # the next chunk of $PLAN (default: pilot)
#   PLAN=pilot-fix scripts/run-batch.sh --next 6
#
# One at a time, never in parallel. Stops at the first trial whose agent exits
# non-zero (e.g. a usage limit), so infrastructure failures aren't mixed into
# the results: remove that line from results/results.jsonl and re-run it later.
# Environment: everything run-trial.sh accepts, plus PAUSE_S (default 30).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"

# Keep the Mac awake for the whole batch (sleep pauses agents and inflates wall times).
if [ -z "${BATCH_CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  BATCH_CAFFEINATED=1 exec caffeinate -is "$0" "$@"
fi

export PLAN="${PLAN:-pilot}"
if [ "${1:-}" = "--next" ]; then
  # shellcheck disable=SC2046
  set -- $(python3 "$root/scripts/plan.py" --next "${2:?--next needs a count}")
  [ "$#" -gt 0 ] || { echo "nothing left to run"; exit 0; }
fi
for spec in "$@"; do
  case "$spec" in *" "*|"") echo "bad spec (one task:arm per argument): '$spec'" >&2; exit 2;; esac
  IFS=: read -r t arm <<<"$spec"
  lang="$(python3 "$root/templates/render.py" --lang "$arm")" || { echo "  in '$spec'" >&2; exit 2; }
  [ -d "$root/tasks/$t/$lang/workspace" ] || { echo "no such task in '$spec'" >&2; exit 2; }
done
"$root/scripts/preflight.sh" >/dev/null || { "$root/scripts/preflight.sh"; exit 1; }
echo "=== batch of $#: $*"

n=0
for spec in "$@"; do
  IFS=: read -r task arm <<<"$spec"
  n=$((n + 1))
  echo "=== [$n/$#] $task $arm  $(date -u +%H:%M:%SZ)"
  "$root/scripts/run-trial.sh" "$task" "$arm" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read().splitlines()[-1])
print("    outcome=%s heldout=%s/%s visible_failed=%d loops=%s foreign=%s stale=%s strength=%s cost=$%.2f turns=%s wall=%ss exit=%s"
      % (d["outcome"], d["heldout_pass"], d["heldout_total"], len(d["visible_failed"] or []), d["compile_fix_loops"],
         d["error_lines_foreign"], d["error_lines_stale"], d["test_strength"], d["cost_usd"] or 0, d["turns"], d["wall_s"], d["agent_exit"]))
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
