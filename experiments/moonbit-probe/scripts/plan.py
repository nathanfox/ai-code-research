#!/usr/bin/env python3
"""Print a plan's trial order, or the next chunk of it.

    python3 scripts/plan.py [--plan pilot|pilot-fix|full] [--next N]

  pilot      15 trials: the 5 from-scratch tasks x 3 arms, once each
  pilot-fix  15 trials: the 5 fix variants x 3 arms, once each
  full       90 trials: all 10 variants x 3 arms x 3 repeats

Order: blocks of 3, one task variant in all three arms (shuffled within the
block), blocks shuffled with a fixed seed. Any chunk of 3, 6, 9, ... trials
therefore covers the arms equally, so stopping early (a usage limit) never
favors one arm. --next N skips trials of THIS plan already in
results/results.jsonl (agent exit 0, not smoke runs), so chunks resume where
the last one stopped.
"""
import argparse
import json
import os
import random
from collections import Counter
from pathlib import Path

TASKS = ["duration", "semver", "csv", "toposort", "allocate"]
ARMS = ["ts", "mb-bare", "mb-docs"]
RESULTS = Path(__file__).resolve().parent.parent / "results" / "results.jsonl"
PLANS = {"pilot": (TASKS, 1, 1), "pilot-fix": ([t + "-fix" for t in TASKS], 1, 2),
         "full": (TASKS + [t + "-fix" for t in TASKS], 3, 3)}


def plan(name):
    variants, repeats, seed = PLANS[name]
    rng = random.Random(seed)
    specs = []
    for _ in range(repeats):
        blocks = []
        for v in variants:
            b = [f"{v}:{a}" for a in ARMS]
            rng.shuffle(b)
            blocks.append(b)
        rng.shuffle(blocks)
        specs += [s for b in blocks for s in b]
    for i in range(0, len(specs), 3):
        assert sorted(s.split(":")[1] for s in specs[i:i + 3]) == sorted(ARMS)
    return specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=os.environ.get("PLAN") or "pilot", choices=sorted(PLANS))
    ap.add_argument("--next", type=int)
    a = ap.parse_args()
    specs = plan(a.plan)
    if a.next is None:
        print(" ".join(specs))
        return
    done = Counter()
    if RESULTS.exists():
        for line in RESULTS.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if not r.get("smoke") and r.get("agent_exit") == 0 and r.get("plan") == a.plan:
                    done[f"{r['task']}:{r['arm']}"] += 1
    todo = []
    for s in specs:
        if done[s] > 0:
            done[s] -= 1
        else:
            todo.append(s)
    print(" ".join(todo[:a.next]))


if __name__ == "__main__":
    main()
