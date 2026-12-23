#!/usr/bin/env python3
"""Re-grade finished trials after the grader changes.

    python3 scripts/regrade.py            # every trial in results/results.jsonl

For each trial: re-runs analyze_transcript.py and evaluate.py on the kept run
directory (results/runs/<id>), then rebuilds its results line with record.py.
The trial's own facts (wall time, exit code, sleep, source revision, cost,
tokens) come from the run directory or the old line and don't change; only
graded fields can. The previous eval.json is kept as eval.prev.json and the
previous results.jsonl as results.jsonl.bak. Prints what changed.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import record  # noqa: E402

RESULTS = ROOT / "results" / "results.jsonl"
rows = [json.loads(l) for l in RESULTS.read_text().splitlines() if l.strip()]
grader_rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
out, changes = [], 0
for old in rows:
    d = Path(old["run"])
    if not (d / "work").is_dir():
        print(f"skip (no run dir): {d.name}")
        out.append(old)
        continue
    protected = ",".join(json.loads((d / "oracle-lock.json").read_text())["protected"])
    tr = subprocess.run([sys.executable, str(HERE / "analyze_transcript.py"), str(d / "agent.jsonl"), "--protected", protected],
                        capture_output=True, text=True, check=True).stdout
    (d / "transcript.json").write_text(tr)
    if (d / "eval.json").exists():
        shutil.copy(d / "eval.json", d / "eval.prev.json")
    ev = subprocess.run([sys.executable, str(HERE / "evaluate.py"), old["task"], str(d / "work"), "--manifest",
                         str(d / "oracle-lock.json"), "--agent-json", str(d / "agent.json")],
                        capture_output=True, text=True, check=True).stdout
    (d / "eval.json").write_text(ev)
    new = record.build(str(d), old["task"], old["condition"], old["wall_s"], old["agent_exit"], old["model"],
                       json.dumps(old.get("asleep_s")), "smoke" if old.get("smoke") else "",
                       old.get("source_rev"), old.get("source_dirty"), old.get("tasks_hash"), old.get("plan"))
    new["regraded"] = {"grader_rev": grader_rev, "grader_dirty": True}
    diff = sorted(k for k in set(old) | set(new) if k != "regraded" and old.get(k) != new.get(k))
    if diff:
        changes += 1
        print(f"{d.name}:")
        for k in diff:
            print(f"    {k}: {json.dumps(old.get(k))[:80]} -> {json.dumps(new.get(k))[:80]}")
    out.append(new)
shutil.copy(RESULTS, RESULTS.with_suffix(".jsonl.bak"))
RESULTS.write_text("".join(json.dumps(r) + "\n" for r in out))
print(f"\n{len(rows)} trials regraded, {changes} changed")
