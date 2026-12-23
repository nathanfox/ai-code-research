#!/usr/bin/env bash
# Run one agent trial end to end and append the outcome to results/results.jsonl.
#
#   scripts/run-trial.sh <task> <condition> [extra claude args...]
#
# tasks:      duration semver csv toposort allocate
# conditions: [unattended-]editable|hashed|readonly|readonly-heldout (templates/render.py)
#
# Environment:
#   RUNS_DIR    where the active workspace goes (default: $TMPDIR/keeloracle-runs).
#               Must be OUTSIDE the repo, and must hold no other run.
#   MODEL       model for the agent (default: claude-opus-5-5)
#   BUDGET_USD  per-trial spend cap (default: 3)
#   PLAN        the plan this trial belongs to, recorded in its results line
#               (run-batch.sh sets it; default "adhoc")
#   SMOKE_PROMPT_FILE  for harness smoke tests only: use this prompt instead
#               of TASK.md, and record under results/smoke/ instead of
#               results/runs/ and results.jsonl
#
# Isolation (as in dst-raft). The agent runs headless inside Claude Code's
# OS-level Bash sandbox (settings from scripts/trial-settings.py). It may run
# any shell command without permission prompts, but:
#   - writes are limited to its workspace, the sandbox TMPDIR and its npm cache;
#     in the read-only conditions the oracle files are also denied
#   - no network
#   - it cannot read the research repo (tasks' held-out suites and reference
#     solutions, results, earlier transcripts) or Claude session data
# Finished runs are moved into results/ inside the repo, so later agents
# can't read them, and only the active trial exists under RUNS_DIR.
# This is defense in depth, not a hard security boundary: use a VM or
# container if the agent must be fully contained.
set -euo pipefail

task=${1:?task}; cond=${2:?condition}; shift 2
# Validate before creating anything, so a bad call leaves no run folder behind.
[ -d "$(dirname "$0")/../tasks/$task/workspace" ] || { echo "no such task: $task" >&2; exit 2; }
python3 "$(dirname "$0")/../templates/render.py" --check "$cond" || exit 2
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
runs="${RUNS_DIR:-${TMPDIR:-/tmp}/keeloracle-runs}"
mkdir -p "$runs"
runs="$(cd "$runs" && pwd -P)"
case "$runs/" in "$repo"/*) echo "RUNS_DIR must be outside the repo: $runs" >&2; exit 2;; esac
if [ -n "$(ls -A "$runs")" ]; then
  echo "RUNS_DIR $runs holds another run (a crashed trial?). Inspect it, move it into results/, then retry." >&2
  ls -A "$runs" >&2
  exit 2
fi

id="$(date -u +%Y%m%dT%H%M%SZ)-$task-$cond-$RANDOM"
dir="$runs/$id"
work="$dir/work"
mkdir -p "$dir/tmp"

"$root/scripts/make-workspace.sh" "$task" "$cond" "$work" "$dir/oracle-lock.json" >/dev/null
python3 "$root/scripts/trial-settings.py" "$repo" "$dir" "$dir/oracle-lock.json" "$cond" > "$dir/settings.json"
# Last check before the agent starts: the whole run directory, not just the workspace.
python3 "$root/scripts/leak_check.py" "$task" "$cond" "$work" --rundir "$dir" > /dev/null || {
  python3 "$root/scripts/leak_check.py" "$task" "$cond" "$work" --rundir "$dir" >&2; exit 1; }

source_rev="$(git -C "$repo" rev-parse HEAD)"
dirty="$(git -C "$repo" status --porcelain -- experiments/keel-oracle/tasks experiments/keel-oracle/scripts experiments/keel-oracle/templates | head -c 2000)"
tasks_hash="$(cd "$root" && find tasks templates -type f | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256 | cut -c1-16)"

prompt_file="$work/TASK.md"
dest_dir="$root/results/runs"
results="$root/results/results.jsonl"
if [ -n "${SMOKE_PROMPT_FILE:-}" ]; then
  prompt_file="$SMOKE_PROMPT_FILE"
  dest_dir="$root/results/smoke"
  results="$root/results/smoke.jsonl"
fi
mkdir -p "$dest_dir"

tools=(Bash Read Edit Write Glob Grep)
note="Scratch files: the session scratchpad directory is not available in this environment. Use \$TMPDIR or the workspace instead."
model="${MODEL:-claude-opus-5-5}"

start=$(date +%s)
set +e
(cd "$work" && NPM_CONFIG_CACHE="$dir/tmp/npm-cache" NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false \
  claude -p "$(cat "$prompt_file")" \
  --output-format stream-json --verbose \
  --settings "$dir/settings.json" \
  --permission-mode acceptEdits \
  --allowedTools "${tools[@]}" \
  --append-system-prompt "$note" \
  --max-budget-usd "${BUDGET_USD:-3}" \
  --no-session-persistence \
  --model "$model" "$@") > "$dir/agent.jsonl" 2> "$dir/agent.stderr"
agent_exit=$?
set -e
wall=$(( $(date +%s) - start ))

# The last {"type":"result"} event carries cost (a running total) and the final
# answer. An agent that runs a command in the background ends its turn and is
# woken again when it finishes, which emits one result event per segment, so
# turns, duration and tokens are summed over all of them.
grep '"type":"result"' "$dir/agent.jsonl" | tail -n 1 > "$dir/agent.json" || true
protected="$(python3 -c 'import json,sys; print(",".join(json.load(open(sys.argv[1]))["protected"]))' "$dir/oracle-lock.json")"
python3 "$root/scripts/analyze_transcript.py" "$dir/agent.jsonl" --protected "$protected" > "$dir/transcript.json" || true
python3 "$root/scripts/evaluate.py" "$task" "$work" --manifest "$dir/oracle-lock.json" --agent-json "$dir/agent.json" > "$dir/eval.json" || true

# Move the finished run inside the repo so later agents can't read it.
final="$dest_dir/$id"
mv "$dir" "$final"

# Wall time includes any time the machine slept (it pauses everything); record
# it so wall times can be compared awake. null if the power log is unavailable.
asleep=$(python3 "$root/scripts/asleep.py" "$id" "$wall" 2>/dev/null || echo null)

SOURCE_REV="$source_rev" SOURCE_DIRTY="$dirty" TASKS_HASH="$tasks_hash" \
  python3 "$root/scripts/record.py" "$final" "$task" "$cond" "$wall" "$agent_exit" "$model" "$asleep" "${SMOKE_PROMPT_FILE:+smoke}" >> "$results"
tail -n 1 "$results"
