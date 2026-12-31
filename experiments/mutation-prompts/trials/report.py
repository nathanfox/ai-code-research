#!/usr/bin/env python3
"""Apply the plan's rules to graded attempts. Usage: report.py step1|step2 [--results folder]   or: report.py selftest

Step 1: go if `general` catches 70% of the returning bugs or fewer, averaged over the libraries.
Step 2: `mutants` wins if it catches at least 10 points more, p < 0.05, it is ahead in at least 2 of 3 libraries, and it doesn't lock in more
hidden bugs. p comes from a one-sided sign-flip test: for each bug, the difference between the arms' catch rates; how often is the average
difference at least this large if the sign of every bug's difference is random?"""
import collections
import json
import random
import sys
from pathlib import Path
from statistics import mean

from shared import LIBS, ROOT


def signflip(diffs, n=20000, seed=1):
    rng, real = random.Random(seed), sum(diffs) - 1e-9
    d = [x for x in diffs if x]
    return (1 + sum(sum(x if rng.random() < 0.5 else -x for x in d) >= real for _ in range(n))) / (n + 1)


def load(results, plan):
    out = []
    for line in open(results / "trials.jsonl"):
        t = json.loads(line)
        if t["plan"] == plan:
            g = results / "runs" / t["id"] / "grade.json"
            t["grade"] = json.loads(g.read_text()) if g.exists() else {"verdict": "not graded"}
            out.append(t)
    return out


def rates(ts):
    """{(library, bug): share of attempts that caught it}"""
    hits = collections.defaultdict(list)
    for t in ts:
        for b, x in t["grade"]["returning"].items():
            hits[t["library"], b].append(x["caught"])
    return {k: mean(v) for k, v in hits.items()}


def by_library(r):
    return {lib: mean(v for (x, _), v in r.items() if x == lib) for lib in LIBS if any(x == lib for x, _ in r)}


def table(ts):
    for t in sorted(ts, key=lambda t: (t["library"], t["arm"], t["repeat"])):
        g = t["grade"]
        print(f"  {t['library']:11} {t['arm']:7} {t['repeat']}  ${t['cost_usd'] or 0:.2f}  {len(t['rounds']):2} rounds  {len(t['shown']):3} shown  " +
              (f"caught {g['caught']} of {len(g['returning'])}, found {g['found']}, locked in {g['locked_in']}" + (f", LOOK AT {g['look_at']}" if g["look_at"] else "") if g["verdict"] == "graded" else g["verdict"].upper()))


def step2(general, mutants, locked):
    """the four conditions, from {(library, bug): rate} for each arm and the number of locked-in bugs per attempt"""
    lg, lm = by_library(general), by_library(mutants)
    gain = 100 * (mean(lm.values()) - mean(lg.values()))
    p = signflip([mutants[k] - general[k] for k in sorted(general)])
    ahead = sum(lm[x] > lg[x] for x in lg)
    return [(f"at least 10 points more: {gain:+.1f}", gain >= 10), (f"p below 0.05: {p:.3f}", p < 0.05), (f"ahead in at least 2 libraries: {ahead}", ahead >= 2),
            (f"doesn't lock in more hidden bugs: {locked[1]:.2f} against {locked[0]:.2f} per attempt", locked[1] <= locked[0])]


def selftest():
    """how often the first three rules hold: bugs differ a lot in difficulty, `general` catches half on average, the gain varies from bug to bug"""
    for gain in (0, 0.13, 0.2, 0.27):
        rng, wins, n, true = random.Random(7), 0, 1000, []
        for _ in range(n):
            g, m = {}, {}
            for lib in LIBS:
                for b in range(8):
                    p = rng.betavariate(0.8, 0.8)
                    q = min(1, max(0, p + rng.gauss(gain, 0.15)))
                    true.append(q - p)
                    g[lib, b], m[lib, b] = mean(rng.random() < p for _ in range(6)), mean(rng.random() < q for _ in range(6))
            lg, lm = by_library(g), by_library(m)
            if mean(lm.values()) - mean(lg.values()) >= 0.1 and sum(lm[x] > lg[x] for x in lg) >= 2:
                wins += signflip([m[k] - g[k] for k in g], 1000) < 0.05
        print(f"true gain {100 * mean(true):4.1f} points on average: `mutants` wins {100 * wins / n:.0f}% of the time")


def main():
    if sys.argv[1:] == ["selftest"]:
        return selftest()
    plan, results = sys.argv[1], Path(sys.argv[3]) if "--results" in sys.argv else ROOT / "results"
    ts = load(results, plan)
    table(ts)
    lost = [json.loads(x) for x in open(results / "interrupted.jsonl")] if (results / "interrupted.jsonl").exists() else []
    lost = sum(x["plan"] == plan for x in lost)
    bad = [t for t in ts if t["grade"]["verdict"] != "graded"]
    if bad:
        sys.exit(f"{len(bad)} attempts are unclear or not graded: no result yet")
    if lost and lost >= (len(ts) + lost) / 4:
        print(f"WARNING: {lost} of {len(ts) + lost} attempts had no result, so the plan says to fix the harness first")
    r = {arm: rates([t for t in ts if t["arm"] == arm]) for arm in ("general", "mutants")}
    for arm, x in r.items():
        if x:
            print(f"{arm}: " + ", ".join(f"{k} {100 * v:.0f}%" for k, v in by_library(x).items()) + f", average {100 * mean(by_library(x).values()):.1f}%")
    if plan.startswith("step1"):
        a = 100 * mean(by_library(r["general"]).values())
        print("GO" if a <= 70 else "STOP: asking for better tests is enough", f"({a:.1f}%, limit 70%)")
    else:
        locked = [mean(t["grade"]["locked_in"] for t in ts if t["arm"] == arm) for arm in ("general", "mutants")]
        rules = step2(r["general"], r["mutants"], locked)
        for text, ok in rules:
            print(f"  {'yes' if ok else 'NO '}  {text}")
        first = all(ok for _, ok in rules[:3])
        print("`mutants` wins" if first and rules[3][1] else "`mutants` catches more, but also locks in more: a trade-off, not a win" if first else "no clear difference")
    print("Found and locked-in bugs, and files marked LOOK AT, still have to be checked by hand.")


if __name__ == "__main__":
    main()
