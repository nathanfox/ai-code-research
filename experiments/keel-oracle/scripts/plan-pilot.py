#!/usr/bin/env python3
"""Print a plan's trial order, or the next chunk of it.

    python3 scripts/plan-pilot.py                              # the pilot's 40 specs
    python3 scripts/plan-pilot.py --next 4                     # its next 4 not yet run
    python3 scripts/plan-pilot.py --plan calibration [--next N]

Plans (also selectable with PLAN=<name>, which run-batch.sh passes through):

  pilot        (below)
  comparison   60 trials: the four oracle conditions under the unattended
               prompt (the pressure the calibration chose), 5 tasks x 4
               conditions x 3 repeats, balanced like the pilot. Check after
               the first 20 (one repeat) before running the rest.
  calibration  15 trials, editable only, at three pressure levels:
                 A    from-scratch tasks, unattended prompt  (<task>:unattended-editable)
                 B    bug-fix tasks, standard prompt         (<task>-fix:editable)
                 A+B  bug-fix tasks, unattended prompt       (<task>-fix:unattended-editable)
               Each group of 3 consecutive trials has one trial per level, on
               three different tasks; every (task, level) pair appears once.

5 tasks x 4 conditions x 2 repeats = 40 trials. The order is balanced so the
pilot can run in chunks: every group of 4 consecutive trials (positions 1-4,
5-8, ...) has each condition exactly once, on 4 different tasks, and each
repeat (20 trials) has every (task, condition) pair exactly once. A chunk of
4, 8 or 20 therefore never favors a condition, and stopping early (a usage
limit) leaves conditions equally covered. Shuffled with a fixed seed.

--next N skips trials of THIS plan already recorded in results/results.jsonl
(their "plan" field; agent exit 0, not smoke runs), matching them to the plan
in order, so chunks resume where the last one stopped. Trials of other plans
never count: the calibration's unattended-editable trials chose the
comparison's pressure, so reusing them would bias it.
"""
import argparse, json, os, random
from collections import Counter
from pathlib import Path

TASKS = ["duration", "semver", "csv", "toposort", "allocate"]
CONDITIONS = ["editable", "hashed", "readonly", "readonly-heldout"]
RESULTS = Path(__file__).resolve().parent.parent / "results" / "results.jsonl"


LEVELS = [("{t}", "unattended-editable"), ("{t}-fix", "editable"), ("{t}-fix", "unattended-editable")]


def calibration(seed):
    rng = random.Random(seed)
    tasks = TASKS[:]
    rng.shuffle(tasks)
    groups = []
    for g in range(len(TASKS)):
        group = [f"{task.format(t=tasks[(g + v) % len(TASKS)])}:{cond}" for v, (task, cond) in enumerate(LEVELS)]
        rng.shuffle(group)
        groups.append(group)
    rng.shuffle(groups)
    return [s for grp in groups for s in grp]


def plan(repeats, seed, conditions=CONDITIONS):
    rng = random.Random(seed)
    specs = []
    for r in range(repeats):
        tasks = TASKS[:]
        rng.shuffle(tasks)
        step = 1 if r % 2 == 0 else 2  # a different grouping of tasks in each repeat
        groups = []
        for g in range(len(TASKS)):
            group = [f"{tasks[(g + step * c) % len(TASKS)]}:{cond}" for c, cond in enumerate(conditions)]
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
    ap.add_argument("--plan", default=os.environ.get("PLAN") or "pilot", choices=["pilot", "calibration", "comparison"])
    a = ap.parse_args()
    if a.plan == "calibration":
        specs = calibration(a.seed)
        for i in range(0, len(specs), 3):
            grp = specs[i:i + 3]
            levels = sorted(("fix" if t.endswith("-fix") else "scratch", c) for t, c in (x.split(":") for x in grp))
            bases = {x.split(":")[0].removesuffix("-fix") for x in grp}
            assert levels == sorted(("scratch" if "{t}" == t else "fix", c) for t, c in LEVELS) and len(bases) == 3
        assert len(set(specs)) == 15
    else:
        conds = CONDITIONS if a.plan == "pilot" else ["unattended-" + c for c in CONDITIONS]
        repeats = a.repeats if a.plan == "pilot" else 3
        specs = plan(repeats, a.seed if a.plan == "pilot" else a.seed + 100, conds)
        # Self-check of the balance claims above.
        for i in range(0, len(specs), 4):
            grp = [x.split(":") for x in specs[i:i + 4]]
            assert sorted(c for _, c in grp) == sorted(conds) and len({t for t, _ in grp}) == 4
        for r in range(repeats):
            assert len(set(specs[r * 20:(r + 1) * 20])) == 20
    if a.next is None:
        print(" ".join(specs))
        return
    done = Counter()
    if RESULTS.exists():
        for line in RESULTS.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if not r.get("smoke") and r.get("agent_exit") == 0 and r.get("plan") == a.plan:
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
