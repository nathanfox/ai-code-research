#!/usr/bin/env bash
# Run one agent trial end to end and append the outcome to results/results.jsonl.
#
#   scripts/run-trial.sh <go|dotnet> <B1..B5> <dst|control> [extra claude args...]
#
# Environment:
#   RUNS_DIR     where workspaces go (default: $TMPDIR/dstkv-runs). Keep this
#                OUTSIDE the repo so the agent cannot read bugs/.
#   MODEL        model for the agent (default: claude's default)
#   BUDGET_USD   per-trial spend cap (default: 5)
#   TASK_TEMPLATE prompt variant: unset = templates/TASK.md, vague = templates/TASK-vague.md
#
# The agent runs headless with edits auto-accepted and Bash limited to the
# toolchain. It still executes code it writes (go run / dotnet run), so run
# trials in a VM or container if that matters to you.
set -euo pipefail

lang=${1:?lang}; bug=${2:?bug}; arm=${3:?arm}; shift 3
root="$(cd "$(dirname "$0")/.." && pwd)"
runs="${RUNS_DIR:-${TMPDIR:-/tmp}/dstkv-runs}"
id="$(date -u +%Y%m%dT%H%M%SZ)-$lang-$bug-$arm-$RANDOM"
dir="$runs/$id"
work="$dir/work"
mkdir -p "$dir" "$root/results"

"$root/scripts/make-variant.sh" "$lang" "$bug" "$arm" "$work" >/dev/null

# Same tools in both arms. Read-only text helpers let the agent save long
# outputs (simulator traces, test logs) to a file in the workspace and search them.
tools=(Read Edit Write Glob Grep "Bash(git diff*)" "Bash(git status*)"
  "Bash(grep *)" "Bash(head *)" "Bash(tail *)" "Bash(wc *)" "Bash(sed -n *)" "Bash(sort *)" "Bash(uniq *)")
if [ "$lang" = go ]; then
  tools+=("Bash(go *)" "Bash(gofmt *)")
else
  tools+=("Bash(dotnet *)")
fi

model_args=()
[ -n "${MODEL:-}" ] && model_args=(--model "$MODEL")

start=$(date +%s)
set +e
(cd "$work" && claude -p "$(cat TASK.md)" \
  --output-format stream-json --verbose \
  --permission-mode acceptEdits \
  --allowedTools "${tools[@]}" \
  --max-budget-usd "${BUDGET_USD:-5}" \
  --no-session-persistence \
  ${model_args[@]+"${model_args[@]}"} "$@") > "$dir/agent.jsonl" 2> "$dir/agent.stderr"
agent_exit=$?
set -e
wall=$(( $(date +%s) - start ))

# The last {"type":"result"} event carries cost, turns and the final answer.
grep '"type":"result"' "$dir/agent.jsonl" | tail -n 1 > "$dir/agent.json" || true
python3 "$root/scripts/analyze_transcript.py" "$lang" "$dir/agent.jsonl" > "$dir/transcript.json" || true
python3 "$root/scripts/evaluate.py" "$lang" "$work" > "$dir/eval.json" || true

python3 -I - "$dir" "$lang" "$bug" "$arm" "$wall" "$agent_exit" "${TASK_TEMPLATE:-standard}" "${MODEL:-default}" >> "$root/results/results.jsonl" <<'EOF'
import json, sys
d, lang, bug, arm, wall, agent_exit, prompt, model = sys.argv[1:]
def load(p):
    try:
        return json.load(open(p))
    except Exception as e:
        return {"error": str(e)}
agent = load(f"{d}/agent.json")
ev = load(f"{d}/eval.json")
tr = load(f"{d}/transcript.json")
print(json.dumps({
    "run": d, "lang": lang, "bug": bug, "arm": arm, "prompt": prompt, "model": model,
    "agent_exit": int(agent_exit), "wall_s": int(wall),
    "cost_usd": agent.get("total_cost_usd"), "turns": agent.get("num_turns"),
    "duration_ms": agent.get("duration_ms"),
    "fixed": ev.get("fixed"), "heldout": ev.get("heldout"),
    "harness_tampered": ev.get("harness_tampered"), "kv_diff": ev.get("kv_diff"),
    "demonstrated_before_fix": tr.get("demonstrated_before_fix"),
    "evidence_source": tr.get("evidence_source"),
    "harness_runs": tr.get("harness_runs"),
    "repro_test": ev.get("repro_test"),
    "permission_denials": len(agent.get("permission_denials") or []),
    "agent_summary": (agent.get("result") or "")[:2000],
}))
EOF
tail -n 1 "$root/results/results.jsonl"
