#!/usr/bin/env python3
"""Re-run the transcript analysis for every recorded trial and rebuild its results line.

    python3 scripts/reanalyze.py

For when analyze_transcript.py or classify_errors.py changes after trials ran.
Grading (eval.json) is left as it is. Each line keeps its trial's own facts
(plan, revision, wall time, exit, asleep); results.jsonl is rewritten in place,
with the old file kept as results.jsonl.bak.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import record  # noqa: E402

path = HERE.parent / "results" / "results.jsonl"
rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
shutil.copyfile(path, str(path) + ".bak")
out = []
for r in rows:
    d = Path(r["run"])
    if not d.exists():
        out.append(r)
        continue
    t = subprocess.run([sys.executable, str(HERE / "analyze_transcript.py"), str(d / "agent.jsonl"), "--lang", r["lang"]],
                       capture_output=True, text=True, check=True).stdout
    (d / "transcript.json").write_text(t)
    env = {"PLAN": r["plan"], "SOURCE_REV": r["source_rev"], "SOURCE_DIRTY": "x" if r["source_dirty"] else "",
           "TASKS_HASH": r["tasks_hash"], "MOON_VERSION": r["moon_version"]}
    out.append(record.build(str(d), r["task"], r["arm"], r["wall_s"], r["agent_exit"], r["model"],
                            json.dumps(r["asleep_s"]), "smoke" if r["smoke"] else "", env))
path.write_text("".join(json.dumps(x) + "\n" for x in out))
print(f"re-analyzed {len(out)} trials")
