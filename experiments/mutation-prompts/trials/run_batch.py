#!/usr/bin/env python3
"""Run attempts one at a time until every library and arm has enough: repeat 1 of everything, then repeat 2, and so on.

    run_batch.py --plan step1 --arms general --repeats 3 --max-cost 5 --approved            [--first-only: just one attempt, to measure the cost]
    run_batch.py --plan step2 --arms general mutants --repeats 6 --max-cost 20 --approved

It counts what results/trials.jsonl already holds for this plan and model, so it can be started again after a stop. An attempt without a
result is repeated at most twice. It stops after two of those in a row (a usage limit, for example) and when the next attempt could pass --max-cost."""
import argparse
import json
import random
import subprocess
import sys

from shared import LIBS, ROOT


def records(name, a):
    p = ROOT / "results" / name
    rows = [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []
    return [r for r in rows if r["plan"] == a.plan and r["model"] == a.model]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--arms", nargs="+", required=True, choices=["general", "mutants"])
    ap.add_argument("--repeats", type=int, required=True)
    ap.add_argument("--budget", type=float, default=0.5)
    ap.add_argument("--max-cost", type=float, required=True)
    ap.add_argument("--first-only", action="store_true")
    ap.add_argument("--approved", action="store_true", required=True)
    a = ap.parse_args()
    in_a_row = 0
    for n in range(1, a.repeats + 1):
        cells = [(lib, arm) for lib in LIBS for arm in a.arms]
        random.Random(f"{a.plan}-{n}").shuffle(cells)  # so that no arm always runs first
        for lib, arm in cells:
            same = lambda r: (r["library"], r["arm"], r["repeat"]) == (lib, arm, n)
            while not any(map(same, records("trials.jsonl", a))):
                lost = records("interrupted.jsonl", a)
                cost = sum(r["cost_usd"] or 0 for r in records("trials.jsonl", a) + lost)
                if cost + a.budget > a.max_cost:
                    sys.exit(f"stopped: ${cost:.2f} spent, and one more attempt could pass ${a.max_cost:.2f}")
                if sum(map(same, lost)) > 2 or in_a_row >= 2:
                    sys.exit(f"stopped at {lib} {arm} {n}: attempts without a result, see results/interrupted.jsonl")
                r = subprocess.run([sys.executable, "run_trial.py", lib, arm, "--repeat", str(n), "--model", a.model, "--budget", str(a.budget), "--plan", a.plan, "--approved"], cwd=ROOT / "trials")
                if r.returncode and len(records("interrupted.jsonl", a)) == len(lost):
                    sys.exit("stopped: the harness itself failed")
                in_a_row = in_a_row + 1 if r.returncode else 0
                if a.first_only:
                    return
    done = records("trials.jsonl", a)
    print(f"done: {len(done)} attempts, ${sum(r['cost_usd'] or 0 for r in done):.2f}")


if __name__ == "__main__":
    main()
