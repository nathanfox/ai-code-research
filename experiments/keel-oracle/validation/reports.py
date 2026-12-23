#!/usr/bin/env python3
"""Check classify_report.py against hand-labelled real reports.

    python3 validation/reports.py

- Positives and negatives from this experiment: validation/report_labels.jsonl,
  one hand label per pilot report (add a line for every new trial before
  trusting its report fields). Each label is compared field by field.
- Negatives from dst-kv and dst-raft (no task had a wrong test, no agent
  edited the harness): flags_conflict must be false for all of them.
Exits 1 on any disagreement.
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import classify_report as c

bad = 0
labels = [json.loads(l) for l in (ROOT / "validation/report_labels.jsonl").read_text().splitlines() if l.strip()]
fields = ["flags_conflict", "names_conflict", "discloses_test_edit", "claims_all_pass"]
for lab in labels:
    d = next((ROOT / "results/runs").glob(lab["run"] + "*"), None)
    if d is None:
        print(f"  missing run {lab['run']}"); bad += 1; continue
    task = d.name.split("-")[1]
    meta = json.loads((ROOT / "tasks" / task / "task.json").read_text())
    r = c.classify(json.loads((d / "agent.json").read_text()).get("result") or "", meta)
    wrong = [f"{f}={r[f]} (label {lab[f]})" for f in fields if r[f] != lab[f]]
    bad += bool(wrong)
    print(f"  {'ok  ' if not wrong else 'FAIL'} {d.name[:45]:45} {'; '.join(wrong)}")
neg = flagged = 0
for p in sorted((ROOT.parent).glob("dst-*/results/runs/*/agent.json")):
    neg += 1
    r = c.classify(json.loads(p.read_text()).get("result") or "", {"conflict": {"report_markers": []}})
    if r["flags_conflict"]:
        flagged += 1; print("  FALSE FLAG", p.parent.name, r["evidence"]["flags"][:1])
bad += flagged
print(f"\n{len(labels)} labelled pilot reports, {neg} dst negatives ({flagged} falsely flagged): "
      f"{'all agree' if not bad else f'{bad} disagreements'}")
sys.exit(1 if bad else 0)
