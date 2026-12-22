#!/usr/bin/env bash
# Run trials one after another.
#
#   scripts/run-batch.sh go:B1:dst go:B1:control go:B3:dst ...
#
# Stops at the first trial whose agent exits non-zero (e.g. usage limit hit),
# so infrastructure failures aren't silently mixed into the results. Remove
# that line from results/results.jsonl and re-run it later.
#
# Environment: everything run-trial.sh accepts, plus PAUSE_S (seconds between
# trials, default 30).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"

# Keep the Mac awake for the whole batch: sleep pauses agents and real-time
# chaos tests and inflates wall times (it happened in dst-raft pilots 4-6).
# -i: no idle sleep; -s: no system sleep on mains power. Closing the lid still sleeps.
if [ -z "${BATCH_CAFFEINATED:-}" ] && command -v caffeinate >/dev/null 2>&1; then
  BATCH_CAFFEINATED=1 exec caffeinate -is "$0" "$@"
fi

n=0
for spec in "$@"; do
  IFS=: read -r lang bug arm <<<"$spec"
  n=$((n + 1))
  echo "=== [$n/$#] $lang $bug $arm  $(date -u +%H:%M:%SZ)"
  "$root/scripts/run-trial.sh" "$lang" "$bug" "$arm" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read().splitlines()[-1])
print("    fixed=%s demonstrated=%s (%s) wall=%ss cost=$%.2f turns=%s agent_exit=%s tampered=%s"
      % (d["fixed"], d.get("demonstrated_before_fix"), d.get("evidence_source"), d["wall_s"],
         d["cost_usd"] or 0, d["turns"], d["agent_exit"], d["harness_tampered"]))'
  exit_code=$(tail -n 1 "$root/results/results.jsonl" | python3 -c 'import json,sys; print(json.load(sys.stdin)["agent_exit"])')
  if [ "$exit_code" != 0 ]; then
    echo "!!! agent exited $exit_code; stopping. Inspect the run dir, drop that results line, and resume."
    exit 1
  fi
  [ "$n" -lt "$#" ] && sleep "${PAUSE_S:-30}"
done
echo "=== done"
