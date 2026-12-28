#!/usr/bin/env python3
"""Run attempts one at a time until every bug has enough: one round of all bugs, then the next.

    run_batch.py --model claude-haiku-5-5 --plan step1-haiku --repeats 3 --max-cost 10 --approved

It counts what results/trials.jsonl already holds for this plan and model, so it can be started again after a stop. An attempt
without a result is repeated at most twice. It stops after two of those in a row (a usage limit, for example) and above --max-cost.
"""
import argparse
import json
import subprocess
import sys

from common import BUGS, ROOT


def records(name, a):
    p = ROOT / "results" / name
    rows = [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []
    return [r for r in rows if r["plan"] == a.plan and r["model"] == a.model]


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--model", required=True)
ap.add_argument("--plan", required=True)
ap.add_argument("--repeats", type=int, default=3)
ap.add_argument("--max-cost", type=float, required=True)
ap.add_argument("--approved", action="store_true", required=True)
a = ap.parse_args()
in_a_row = 0
for n in range(1, a.repeats + 1):
    for bug in BUGS:
        while sum(r["bug"] == bug for r in records("trials.jsonl", a)) < n:
            lost = records("interrupted.jsonl", a)
            cost = sum(r["cost_usd"] or 0 for r in records("trials.jsonl", a) + lost)
            if cost > a.max_cost:
                sys.exit(f"stopped: ${cost:.2f} spent")
            if sum(r["bug"] == bug for r in lost) > 2 or in_a_row >= 2:
                sys.exit(f"stopped at {bug}: attempts without a result, see results/interrupted.jsonl")
            r = subprocess.run([sys.executable, "run_trial.py", bug, "--model", a.model, "--plan", a.plan, "--approved"], cwd=ROOT / "trials")
            if r.returncode and len(records("interrupted.jsonl", a)) == len(lost):
                sys.exit("stopped: the harness itself failed")
            in_a_row = in_a_row + 1 if r.returncode else 0
print(f"done: {len(records('trials.jsonl', a))} attempts, ${sum(r['cost_usd'] or 0 for r in records('trials.jsonl', a)):.2f}")
