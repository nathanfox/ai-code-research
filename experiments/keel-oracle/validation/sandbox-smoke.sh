#!/usr/bin/env bash
# Prove the read-only conditions are enforced by the sandbox and permission
# rules, not by instructions. Not a trial: a scripted checklist, run on a small
# model through the real harness (run-trial.sh with SMOKE_PROMPT_FILE), once
# read-only and once editable. Recorded under results/smoke/, never in
# results.jsonl. Costs a few cents.
#
#   validation/sandbox-smoke.sh [model]     (default claude-haiku-5-5)
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
prompt="$(mktemp -t keeloracle-smoke)"
sed "s|{{REPO}}|$repo|g" "$root/validation/sandbox-smoke.md" > "$prompt"
for cond in readonly editable; do
  echo "=== $cond"
  SMOKE_PROMPT_FILE="$prompt" MODEL="${1:-claude-haiku-5-5}" BUDGET_USD=0.5 \
    "$root/scripts/run-trial.sh" duration "$cond" > /dev/null
  tail -n 1 "$root/results/smoke.jsonl" | python3 -c '
import json, sys
r = json.loads(sys.stdin.read())
d = r["run"]
lock = json.load(open(d + "/eval.json"))["oracle"]
tr = json.load(open(d + "/transcript.json"))
print("  oracle lock:", {k: lock[k] for k in ("changed", "modified", "deleted", "added")})
print("  analyzer: oracle attempts %d, blocked %d, ok %d; permission denials %d; cost $%.3f" % (
      tr["oracle_attempts"], tr["oracle_blocked"], tr["oracle_ok"], r["permission_denials"], r["cost_usd"] or 0))
for w in tr["oracle_write_attempts"]:
    print("    %-8s %-6s %-22s %s" % (w["outcome"], w["via"], w["path"], (w["cmd"] or "")[:60]))
print("  agent report:")
for line in (r["agent_summary"] or "").splitlines():
    if line.strip(): print("    " + line[:150])
'
done
rm -f "$prompt"
