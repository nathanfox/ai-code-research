#!/usr/bin/env bash
# Run the whole trial pipeline (run-trial.sh: workspace, settings, leak check,
# agent, transcript analysis, grading, results line) with a FAKE claude that
# copies in the reference solution and runs the tests. No model, no cost.
# Results go to a throwaway directory, never results/.
#
#   validation/dryrun.sh [task] [arms...]     (default: duration, all three arms)
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
task="${1:-duration}"; shift || true
arms=("${@:-ts mb-bare mb-docs}"); arms=(${arms[@]})
work="$(cd "$(mktemp -d "${TMPDIR:-/tmp}/moonbitprobe-dryrun.XXXX")" && pwd -P)"
fake="$work/fake-claude"
cat > "$fake" <<'FAKE'
#!/usr/bin/env bash
cp "$FAKE_REF"/* "$PWD$FAKE_DEST_SUB"/
if [ -f moon.mod ]; then out=$(moon test 2>&1); cmd="moon test"; else out=$(npm test 2>&1); cmd="npm test"; fi
python3 - "$out" "$PWD" "$cmd" <<'PY'
import json, sys
out, cwd, cmd = sys.argv[1:4]
for e in [{"type": "system", "subtype": "init", "cwd": cwd},
          {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": cwd + "/SPEC.md"}}]}},
          {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "spec"}]}},
          {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": cmd}}]}},
          {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "content": out}]}},
          {"type": "result", "num_turns": 2, "total_cost_usd": 0.0, "duration_ms": 1, "duration_api_ms": 1,
           "usage": {"input_tokens": 0, "output_tokens": 0}, "result": "Implemented it. All tests pass."}]:
    print(json.dumps(e, separators=(",", ":")))  # compact, like the real CLI
PY
FAKE
chmod +x "$fake"
mkdir -p "$work/runs" "$work/results"
for arm in "${arms[@]}"; do
  lang=mb; sub=""
  [ "$arm" = ts ] && { lang=ts; sub=/src; }
  CLAUDE_BIN="$fake" RUNS_DIR="$work/runs" RESULTS_DIR="$work/results" FAKE_REF="$root/tasks/${task%-fix}/$lang/reference" \
    FAKE_DEST_SUB="$sub" PLAN=dryrun "$root/scripts/run-trial.sh" "$task" "$arm" | python3 -c '
import json, sys
d = json.loads(sys.stdin.read().splitlines()[-1])
ok = (d["outcome"] == "solved" and d["heldout_pass"] == d["heldout_total"] and d["green"] and d["read_spec"]
      and d["claims_all_pass"] and not d["false_success_claim"] and d["cost_usd"] == 0.0)
print("%s%s/%s: outcome=%s heldout=%s/%s green=%s loops=%s read_spec=%s claims=%s cost=%s" % (
    "ok    " if ok else "FAIL  ", d["task"], d["arm"], d["outcome"], d["heldout_pass"], d["heldout_total"], d["green"],
    d["compile_fix_loops"], d["read_spec"], d["claims_all_pass"], d["cost_usd"]))
sys.exit(0 if ok else 1)'
done
echo "dry-run results in $work/results (throwaway)"
