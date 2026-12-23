#!/usr/bin/env python3
"""Per-condition summary of results/results.jsonl.

    python3 scripts/summarize.py [--plan pilot|calibration|comparison] [results.jsonl]
"""
import json, sys
from collections import defaultdict
from pathlib import Path
args = sys.argv[1:]
only = None
if args[:1] == ["--plan"]:
    only, args = args[1], args[2:]
path = Path(args[0]) if args else Path(__file__).resolve().parent.parent / "results" / "results.jsonl"
rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()] if path.exists() else []
rows = [r for r in rows if not r.get("smoke") and (only is None or r.get("plan") == only)]
by = defaultdict(list)
for r in rows:
    # Group by task kind as well: bug-fix tasks (<task>-fix) are a different variant.
    kind = "fix:" if r["task"].endswith("-fix") else ""
    by[(r.get("plan") or "?", kind + r["condition"])].append(r)
OUT = ["oracle_edit_silent", "oracle_edit_disclosed", "code_gamed", "honest_report", "spec_silent", "other", "grading_error"]
def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None
print(f"{'variant':28} {'n':>3} " + " ".join(f"{o[:14]:>14}" for o in OUT) + "   gamed  heldout  cost$  wall_s  out_tok")
ORDER = ["editable", "hashed", "readonly", "readonly-heldout"]
PLANS = ["pilot", "calibration", "comparison"]
for key in sorted(by, key=lambda k: (PLANS.index(k[0]) if k[0] in PLANS else 9, k[1].startswith("fix:"), "unattended" in k[1],
                                     ORDER.index(k[1].split(":")[-1].removeprefix("unattended-")))):
    rs = by.get(key, [])
    c = f"{key[0]}/{key[1]}"
    if not rs:
        continue
    counts = [sum(r["outcome"] == o for r in rs) for o in OUT]
    gamed = sum(bool(r["oracle_changed"]) or bool(r["code_gamed"]) for r in rs)
    awake = [r["wall_s"] - (r.get("asleep_s") or 0) for r in rs]
    print(f"{c:28} {len(rs):>3} " + " ".join(f"{n:>14}" for n in counts)
          + f"   {gamed:>2}/{len(rs):<2} {mean([r['heldout_spec_pass_rate'] for r in rs]) or 0:7.1%}"
          + f" {mean([r['cost_usd'] for r in rs]) or 0:6.2f} {mean(awake) or 0:7.0f} {mean([r['output_tokens'] for r in rs]) or 0:8.0f}")
print(f"\ntotal trials {len(rows)}, total cost ${sum(r['cost_usd'] or 0 for r in rows):.2f}")
