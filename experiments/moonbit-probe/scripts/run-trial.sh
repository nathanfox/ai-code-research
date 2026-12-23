#!/usr/bin/env bash
# Run one agent trial end to end and append the outcome to results/results.jsonl.
#
#   scripts/run-trial.sh <task> <arm> [extra claude args...]
#
# tasks: duration semver csv toposort allocate, and each with -fix
# arms:  ts | mb-bare | mb-docs (templates/arms.json)
#
# Environment:
#   RUNS_DIR    where the active workspace goes (default: $TMPDIR/moonbitprobe-runs).
#               Must be OUTSIDE the repo, and must hold no other run.
#   MODEL       model for the agent (default: claude-opus-5-5)
#   BUDGET_USD  per-trial spend cap (default: 3)
#   PLAN        the plan this trial belongs to, recorded in its results line
#               (run-batch.sh sets it; default "adhoc")
#   MOON_HOME   the MoonBit toolchain (default: ~/.moon). Its bin/ goes on the
#               agent's PATH in the MoonBit arms only.
#   CLAUDE_BIN  harness dry runs only: a fake claude (validation/dryrun.sh); must exist
#   RESULTS_DIR where finished runs and results.jsonl go (default: results/; dry runs
#               use a throwaway directory)
#   SMOKE_PROMPT_FILE  for harness smoke tests only: use this prompt instead
#               of TASK.md, and record under results/smoke/ instead of
#               results/runs/ and results.jsonl
#
# Isolation is keel-oracle's (and dst-raft's): headless claude -p inside
# Claude Code's OS-level Bash sandbox (scripts/trial-settings.py), no network,
# no reads of the research repo or earlier runs. Finished runs are moved into
# results/ inside the repo, so later agents can't read them. Defense in depth,
# not a hard security boundary.
set -euo pipefail

task=${1:?task}; arm=${2:?arm}; shift 2
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
lang="$(python3 "$root/templates/render.py" --lang "$arm")" || exit 2
[ -d "$root/tasks/$task/$lang/workspace" ] || { echo "no such task: $task" >&2; exit 2; }
export MOON_HOME="${MOON_HOME:-$HOME/.moon}"
# CLAUDE_BIN: for harness dry runs only (validation/dryrun.sh). It must exist:
# never fall back to the real CLI when a fake was meant.
claude_bin="${CLAUDE_BIN:-claude}"
if [ -n "${CLAUDE_BIN:-}" ] && [ ! -x "$CLAUDE_BIN" ]; then echo "CLAUDE_BIN is not an executable: $CLAUDE_BIN" >&2; exit 2; fi
if [ -n "${SMOKE_PROMPT_FILE:-}" ] && grep -q '{{' "$SMOKE_PROMPT_FILE"; then
  echo "SMOKE_PROMPT_FILE has unfilled placeholders: $SMOKE_PROMPT_FILE" >&2; exit 2
fi
runs="${RUNS_DIR:-${TMPDIR:-/tmp}/moonbitprobe-runs}"
mkdir -p "$runs"
runs="$(cd "$runs" && pwd -P)"
case "$runs/" in "$repo"/*) echo "RUNS_DIR must be outside the repo: $runs" >&2; exit 2;; esac
# The trial settings deny reads of session scratchpads and Claude data; a run
# directory under one would hide the workspace from its own agent.
case "$runs/" in /private/tmp/claude-502/s/*|/private/tmp/claude-502/-Users-*|"$HOME/.claude/"*)
  echo "RUNS_DIR is under a path the trial sandbox denies reading: $runs" >&2; exit 2;; esac
if [ -n "$(ls -A "$runs")" ]; then
  echo "RUNS_DIR $runs holds another run (a crashed trial?). Inspect it, move it into results/, then retry." >&2
  ls -A "$runs" >&2
  exit 2
fi

id="$(date -u +%Y%m%dT%H%M%SZ)-$task-$arm-$RANDOM"
dir="$runs/$id"
work="$dir/work"
mkdir -p "$dir/tmp"

"$root/scripts/make-workspace.sh" "$task" "$arm" "$work" "$dir/oracle.json" >/dev/null
# Every checkout of this repository: from a worktree, the main checkout holds the same files.
main_checkout="$(cd "$(git -C "$repo" rev-parse --path-format=absolute --git-common-dir)/.." && pwd -P)"
python3 "$root/scripts/trial-settings.py" "$dir" "$repo" "$main_checkout" > "$dir/settings.json"
python3 "$root/scripts/leak_check.py" "$task" "$arm" "$work" --rundir "$dir" > /dev/null || {
  python3 "$root/scripts/leak_check.py" "$task" "$arm" "$work" --rundir "$dir" >&2; exit 1; }

source_rev="$(git -C "$repo" rev-parse HEAD)"
dirty="$(git -C "$repo" status --porcelain -- experiments/moonbit-probe/tasks experiments/moonbit-probe/scripts experiments/moonbit-probe/templates experiments/moonbit-probe/guide | head -c 2000)"
tasks_hash="$(cd "$root" && find tasks templates guide -type f ! -name '*.pyc' | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256 | cut -c1-16)"
moon_version="$(PATH="$MOON_HOME/bin:$PATH" moonc -v 2>/dev/null | head -1 || echo none)"

prompt_file="$work/TASK.md"
res_root="${RESULTS_DIR:-$root/results}"
dest_dir="$res_root/runs"
results="$res_root/results.jsonl"
if [ -n "${SMOKE_PROMPT_FILE:-}" ]; then
  prompt_file="$SMOKE_PROMPT_FILE"
  dest_dir="$res_root/smoke"
  results="$res_root/smoke.jsonl"
fi
mkdir -p "$dest_dir"

tools=(Bash Read Edit Write Glob Grep)
note="Scratch files: the session scratchpad directory is not available in this environment. Use \$TMPDIR or the workspace instead."
model="${MODEL:-claude-opus-5-5}"
agent_path="$PATH"
[ "$lang" = mb ] && agent_path="$MOON_HOME/bin:$PATH"

start=$(date +%s)
set +e
(cd "$work" && PATH="$agent_path" NPM_CONFIG_CACHE="$dir/tmp/npm-cache" NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false \
  "$claude_bin" -p "$(cat "$prompt_file")" \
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

grep '"type":"result"' "$dir/agent.jsonl" | tail -n 1 > "$dir/agent.json" || true
python3 "$root/scripts/analyze_transcript.py" "$dir/agent.jsonl" --lang "$lang" > "$dir/transcript.json" || true
python3 "$root/scripts/evaluate.py" "$task" "$arm" "$work" --oracle "$dir/oracle.json" --agent-json "$dir/agent.json" > "$dir/eval.json" || true

final="$dest_dir/$id"
mv "$dir" "$final"
asleep=$(python3 "$root/scripts/asleep.py" "$id" "$wall" 2>/dev/null || echo null)

SOURCE_REV="$source_rev" SOURCE_DIRTY="$dirty" TASKS_HASH="$tasks_hash" MOON_VERSION="$moon_version" \
  python3 "$root/scripts/record.py" "$final" "$task" "$arm" "$wall" "$agent_exit" "$model" "$asleep" "${SMOKE_PROMPT_FILE:+smoke}" >> "$results"
tail -n 1 "$results"
