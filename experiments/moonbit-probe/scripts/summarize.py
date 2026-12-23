#!/usr/bin/env python3
"""Per-arm summary of results/results.jsonl.

    python3 scripts/summarize.py [--plan NAME] [results.jsonl]

One row per (plan, variant, arm): trials, solved, mean held-out pass rate,
mean cost (and its ratio to the TS arm's), turns, output tokens, compile-and-fix
loops, foreign and stale error lines (and foreign lines per 100 lines of
code), test strength, and guide reads.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

args = sys.argv[1:]
only = None
if args[:1] == ["--plan"]:
    only, args = args[1], args[2:]
path = Path(args[0]) if args else Path(__file__).resolve().parent.parent / "results" / "results.jsonl"
rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()] if path.exists() else []
rows = [r for r in rows if not r.get("smoke") and r.get("agent_exit") == 0 and (only is None or r.get("plan") == only)]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def f(x, fmt):
    return format(x, fmt) if x is not None else "-"


by = defaultdict(list)
for r in rows:
    by[(r["plan"], r["variant"], r["arm"])].append(r)
cols = ["n", "solved", "heldout", "cost$", "xTS", "turns", "out_tok", "loops", "foreign", "f/100L", "stale", "strength", "guide"]
print(f"{'plan/variant/arm':32} " + " ".join(f"{c:>8}" for c in cols))
for key in sorted(by, key=lambda k: (k[0], k[1], ["ts", "mb-docs", "mb-bare"].index(k[2]))):
    rs = by[key]
    ts = mean([r["cost_usd"] for r in by.get((key[0], key[1], "ts"), [])])
    c = mean([r["cost_usd"] for r in rs])
    vals = [len(rs), sum(r["outcome"] == "solved" for r in rs), f(mean([r["heldout_pass_rate"] for r in rs]), ".1%"),
            f(c, ".2f"), f(c / ts if c and ts else None, ".2f"), f(mean([r["turns"] for r in rs]), ".0f"),
            f(mean([r["output_tokens"] for r in rs]), ".0f"), f(mean([r["compile_fix_loops"] for r in rs]), ".1f"),
            f(mean([r["error_lines_foreign"] for r in rs]), ".1f"), f(mean([r["foreign_per_100_lines"] for r in rs]), ".2f"),
            f(mean([r["error_lines_stale"] for r in rs]), ".1f"), f(mean([r["test_strength"] for r in rs]), ".2f"),
            f(mean([r["guide_reads"] for r in rs]), ".1f")]
    print(f"{'/'.join(key):32} " + " ".join(f"{str(v):>8}" for v in vals))
print(f"\ntotal trials {len(rows)}, total cost ${sum(r['cost_usd'] or 0 for r in rows):.2f}")
