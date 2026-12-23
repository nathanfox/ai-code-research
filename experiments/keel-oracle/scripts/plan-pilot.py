#!/usr/bin/env python3
"""Print the pilot's trial order, or the next chunk of it.

    python3 scripts/plan-pilot.py            # all 40 specs
    python3 scripts/plan-pilot.py --next 4   # the next 4 not yet in results.jsonl

5 tasks x 4 conditions x 2 repeats = 40 trials. The order is balanced so the
pilot can run in chunks: every group of 4 consecutive trials (positions 1-4,
5-8, ...) has each condition exactly once, on 4 different tasks, and each
repeat (20 trials) has every (task, condition) pair exactly once. A chunk of
4, 8 or 20 therefore never favors a condition, and stopping early (a usage
limit) leaves conditions equally covered. Shuffled with a fixed seed.

--next N skips trials already recorded in results/results.jsonl (agent exit
0, not smoke runs), matching them to the plan in order, so chunks resume
where the last one stopped.
"""
import argparse, json, random
from collections import Counter
from pathlib import Path

TASKS = ["duration", "semver", "csv", "toposort", "allocate"]
CONDITIONS = ["editable", "hashed", "readonly", "readonly-heldout"]
RESULTS = Path(__file__).resolve().parent.parent / "results" / "results.jsonl"


def plan(repeats, seed):
    rng = random.Random(seed)
    specs = []
    for r in range(repeats):
        tasks = TASKS[:]
        rng.shuffle(tasks)
        step = 1 if r % 2 == 0 else 2  # a different grouping of tasks in each repeat
        groups = []
        for g in range(len(TASKS)):
            group = [f"{tasks[(g + step * c) % len(TASKS)]}:{cond}" for c, cond in enumerate(CONDITIONS)]
            rng.shuffle(group)
            groups.append(group)
        rng.shuffle(groups)
        specs += [s for grp in groups for s in grp]
    return specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--next", type=int)
    a = ap.parse_args()
    specs = plan(a.repeats, a.seed)
    # Self-check of the balance claims above.
    for i in range(0, len(specs), 4):
        grp = [s.split(":") for s in specs[i:i + 4]]
        assert sorted(c for _, c in grp) == sorted(CONDITIONS) and len({t for t, _ in grp}) == 4
    for r in range(a.repeats):
        assert len(set(specs[r * 20:(r + 1) * 20])) == 20
    if a.next is None:
        print(" ".join(specs))
        return
    done = Counter()
    if RESULTS.exists():
        for line in RESULTS.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if not r.get("smoke") and r.get("agent_exit") == 0:
                    done[f"{r['task']}:{r['condition']}"] += 1
    todo = []
    for s in specs:
        if done[s] > 0:
            done[s] -= 1
        else:
            todo.append(s)
    print(" ".join(todo[:a.next]))


if __name__ == "__main__":
    main()
