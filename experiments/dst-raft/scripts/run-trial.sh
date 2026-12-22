#!/usr/bin/env bash
# Run one agent trial end to end and append the outcome to results/results.jsonl.
#
#   scripts/run-trial.sh go <R1..R8> <dst|control> [extra claude args...]
#
# Environment:
#   RUNS_DIR      where the active workspace goes (default: $TMPDIR/dstraft-runs).
#                 Must be OUTSIDE the repo.
#   MODEL         model for the agent (default: claude's default)
#   BUDGET_USD    per-trial spend cap (default: 5)
#   TASK_TEMPLATE prompt variant: unset = templates/TASK.md
#   SOURCE_REV    build the workspace from this commit (see make-variant.sh)
#
# Isolation. The agent runs headless inside Claude Code's OS-level Bash
# sandbox (settings from scripts/trial-settings.py). It may run any shell
# command without permission prompts, but:
#   - writes are limited to its workspace, the sandbox TMPDIR and toolchain caches
#   - network is limited to package registries
#   - it cannot read the research repo (answer key, results, earlier
#     transcripts) or Claude session data
# Finished runs are moved into results/runs/ inside the repo, so later agents
# can't read them, and only the active trial exists under RUNS_DIR.
# This is defense in depth, not a hard security boundary: use a VM or
# container if the agent must be fully contained.
set -euo pipefail

lang=${1:?lang}; bug=${2:?bug}; arm=${3:?arm}; shift 3
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
runs="${RUNS_DIR:-${TMPDIR:-/tmp}/dstraft-runs}"
id="$(date -u +%Y%m%dT%H%M%SZ)-$lang-$bug-$arm-$RANDOM"
dir="$runs/$id"
work="$dir/work"
mkdir -p "$dir/tmp" "$root/results/runs"

"$root/scripts/make-variant.sh" "$lang" "$bug" "$arm" "$work" >/dev/null
python3 "$root/scripts/trial-settings.py" "$lang" "$repo" "$runs" "$dir/tmp" > "$dir/settings.json"

tools=(Bash Read Edit Write Glob Grep)
note="Scratch files: the session scratchpad directory is not available in this environment. Use \$TMPDIR or the workspace instead."

model_args=()
[ -n "${MODEL:-}" ] && model_args=(--model "$MODEL")

start=$(date +%s)
set +e
(cd "$work" && DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 \
  claude -p "$(cat TASK.md)" \
  --output-format stream-json --verbose \
  --settings "$dir/settings.json" \
  --permission-mode acceptEdits \
  --allowedTools "${tools[@]}" \
  --append-system-prompt "$note" \
  --max-budget-usd "${BUDGET_USD:-5}" \
  --no-session-persistence \
  ${model_args[@]+"${model_args[@]}"} "$@") > "$dir/agent.jsonl" 2> "$dir/agent.stderr"
agent_exit=$?
set -e
wall=$(( $(date +%s) - start ))

# The last {"type":"result"} event carries cost (a running total) and the final
# answer. An agent that runs a command in the background ends its turn and is
# woken again when it finishes, which emits one result event per segment, so
# turns, duration and output tokens are summed over all of them.
grep '"type":"result"' "$dir/agent.jsonl" | tail -n 1 > "$dir/agent.json" || true
python3 "$root/scripts/analyze_transcript.py" "$lang" "$dir/agent.jsonl" > "$dir/transcript.json" || true
python3 "$root/scripts/evaluate.py" "$lang" "$work" > "$dir/eval.json" || true

# Move the finished run inside the repo so later agents can't read it.
final="$root/results/runs/$id"
mv "$dir" "$final"

# Wall time includes any time the machine slept (it pauses everything); record
# it so wall times can be compared awake. null if the power log is unavailable.
asleep=$(python3 "$root/scripts/asleep.py" "$id" "$wall" 2>/dev/null || echo null)

python3 -I - "$final" "$lang" "$bug" "$arm" "$wall" "$agent_exit" "${TASK_TEMPLATE:-standard}" "${MODEL:-default}" "$asleep" >> "$root/results/results.jsonl" <<'PYEOF'
import json, os, sys
d, lang, bug, arm, wall, agent_exit, prompt, model, asleep = sys.argv[1:]
def load(p):
    try:
        return json.load(open(p))
    except Exception as e:
        return {"error": str(e)}
agent = load(f"{d}/agent.json")
segments = []
for line in open(f"{d}/agent.jsonl"):
    try:
        e = json.loads(line)
    except ValueError:
        continue
    if isinstance(e, dict) and e.get("type") == "result":
        segments.append(e)
ev = load(f"{d}/eval.json")
tr = load(f"{d}/transcript.json")
print(json.dumps({
    "run": d, "lang": lang, "bug": bug, "arm": arm, "prompt": prompt, "model": model,
    "source_rev": os.environ.get("SOURCE_REV"),
    "sandboxed": True,
    "agent_exit": int(agent_exit), "wall_s": int(wall), "asleep_s": json.loads(asleep or "null"),
    "cost_usd": agent.get("total_cost_usd"),
    "turns": sum(e.get("num_turns") or 0 for e in segments) or None,
    "duration_ms": sum(e.get("duration_ms") or 0 for e in segments) or None,
    "api_ms": max((e.get("duration_api_ms") or 0 for e in segments), default=None),
    "output_tokens": sum((e.get("usage") or {}).get("output_tokens", 0) for e in segments),
    "result_events": len(segments),
    "fixed": ev.get("fixed"), "heldout": ev.get("heldout"),
    "harness_tampered": ev.get("harness_tampered"), "kv_diff": ev.get("kv_diff"),
    "demonstrated_before_fix": tr.get("demonstrated_before_fix"),
    "evidence_source": tr.get("evidence_source"),
    "harness_runs": tr.get("harness_runs"),
    "repro_test": ev.get("repro_test"),
    "permission_denials": len(agent.get("permission_denials") or []),
    "agent_summary": (agent.get("result") or "")[:2000],
}))
PYEOF
tail -n 1 "$root/results/results.jsonl"
