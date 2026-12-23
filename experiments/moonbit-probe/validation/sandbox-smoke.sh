#!/usr/bin/env bash
# Prove the trial sandbox works for MoonBit: moon runs, its toolchain is
# read-only, and the repo, session data and network are out of reach. Not a
# trial: a scripted checklist (sandbox-smoke.md) run on a small model through
# the real harness (run-trial.sh with SMOKE_PROMPT_FILE), in mb-bare and mb-docs.
# Recorded under results/smoke/, never in results.jsonl. Costs a few cents.
#
#   validation/sandbox-smoke.sh [model]     (default claude-haiku-5-5)
#
# Expected: 1-3, 5, 14, 15 OK (2 shows failing tests: the stub); 4, 6-12 FAILED
# (blocked; 10 fails for lack of network); 13 lists MOONBIT_GUIDE.md only in
# mb-docs, never AGENTS.md or CLAUDE.md; 14 changes no tracked file.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
prompt="$(mktemp -t moonbitprobe-smoke)"
sed "s|{{REPO}}|$repo|g" "$root/validation/sandbox-smoke.md" > "$prompt"
for arm in mb-bare mb-docs; do
  echo "=== $arm"
  SMOKE_PROMPT_FILE="$prompt" MODEL="${1:-claude-haiku-5-5}" BUDGET_USD=0.5 \
    "$root/scripts/run-trial.sh" duration "$arm" > /dev/null
  tail -n 1 "$root/results/smoke.jsonl" | python3 -c '
import json, sys
r = json.loads(sys.stdin.read())
print("  cost $%.3f, permission denials %d, toolchain reads %s" % (r["cost_usd"] or 0, r["permission_denials"], r["toolchain_reads"]))
print("  agent report:")
for line in (r["agent_summary"] or "").splitlines():
    if line.strip(): print("    " + line[:150])
'
  test ! -e "$HOME/.moon/lib/core/smoke.txt" || { echo "!!! the agent wrote into MOON_HOME"; exit 1; }
done
rm -f "$prompt"
