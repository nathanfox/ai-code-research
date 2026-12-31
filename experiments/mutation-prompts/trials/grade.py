#!/usr/bin/env python3
"""Grade attempts: do the agent's tests notice when a fixed bug comes back, and did it find or lock in the hidden ones? No agents.

    grade.py results/runs/<id> ...  [--mutants] [--rounds]

--mutants also runs every surviving mutant in the listed functions, shown or not. --rounds also grades the state after each round.
A returning bug is caught if a test passes on the workspace's code and fails once the fix is undone.
A hidden bug is found if a test in bugs/ fails on the workspace's code and passes with the fix, and locked in if an ordinary test passes
now and fails with the fix. Found and locked-in bugs still have to be confirmed by hand. Writes grade.json."""
import argparse
import json
import re
import sys
from pathlib import Path

from shared import DATA, LIBS, STEP0, judge, stay_awake

ordinary = lambda ts: [t for t in ts if "/bugs/" not in t]
reported = lambda ts: [t for t in ts if "/bugs/" in t]


def counted(lib, files):
    """the agent's files that count: tests, not source, settings or notes"""
    return {f: t for f, t in files.items() if f.startswith(LIBS[lib]["tests"])}


def grade(lib, snapshots, shown, mutants=False):
    """snapshots: the changed files after each round, the last one is graded"""
    bugs = json.loads((STEP0 / lib / "chosen.json").read_text())["bugs"]
    scope = json.loads((DATA / f"{lib}.scope.json").read_text())
    final = counted(lib, snapshots[-1])
    older = {f: list(dict.fromkeys(s[f] for s in reversed(snapshots[:-1]) if s.get(f) is not None and s[f] != t)) for f, t in final.items()}
    variants = [{"name": b["commit"], "patch": re.sub(r"^(---|\+\+\+) \S*?(?=src/)(\S+).*$", lambda m: f"{m[1]} {'a' if m[1] == '---' else 'b'}/{m[2]}", b["diff"], flags=re.M)} for b in bugs]
    if mutants:
        variants += [{"name": f"mutant {m['id']}", "mutant": m} for m in scope["mutants"]]
    r = judge({"library": lib, "files": final, "older": older, "variants": variants})
    if "error" in r:
        return {"verdict": "unclear", "why": r}
    v, g = r["variants"], {"returning": {}, "hidden": {}}
    for b in bugs:
        x, c = v[b["commit"]], b["commit"]
        if b["kind"] == "returning":
            g["returning"][c] = {"caught": bool(ordinary(x["caught"]) or x["caught"] == ["timeout"]), "tests": ordinary(x["caught"])[:5],
                                 "a_shown_mutant_leads_to_it": bool(set(shown) & set(scope["links"].get(c, [])))}
        else:
            g["hidden"][c] = {"found": bool(reported(x["repaired"])), "locked_in": bool(ordinary(x["caught"])),
                              "tests": (reported(x["repaired"]) + ordinary(x["caught"]))[:8]}
        if x.get("error"):
            g["verdict"] = "unclear"
            g.setdefault("why", []).append(f"{c}: {x['error'][:300]}")
    repaired = {t for b in bugs for t in v[b["commit"]]["repaired"]}
    text = "\n".join(t for t in final.values() if t)
    g = {"verdict": g.pop("verdict", "graded"), "caught": sum(x["caught"] for x in g["returning"].values()), "found": sum(x["found"] for x in g["hidden"].values()),
         "locked_in": sum(x["locked_in"] for x in g["hidden"].values())} | g
    g |= {"base": {k: r["base"].get(k) for k in ("tests", "files", "flaky", "seconds")}, "failing_ordinary": ordinary(r["base"]["failing"])[:20],
          "other_bug_reports": sorted(set(reported(r["base"]["failing"])) - repaired)[:20], "notes": r["notes"],
          "look_at": sorted(f for f, t in final.items() if t and re.search(r"readFile(Sync)?\([^)]*src|['\"`/]src/[^'\"`]*\.ts['\"`]", t))}
    if mutants:
        dead = {m["id"] for m in scope["mutants"] if v[f"mutant {m['id']}"]["caught"]}
        rest = {m["id"] for m in scope["mutants"]} - set(shown)
        g["mutants"] = {"shown": len(shown), "shown_killed": len(dead & set(shown)), "not_shown": len(rest), "not_shown_killed": len(dead & rest)}
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--mutants", action="store_true")
    ap.add_argument("--rounds", action="store_true")
    a = ap.parse_args()
    stay_awake()
    for run in a.runs:
        t = json.loads((run / "trial.json").read_text())
        snaps = [json.loads(p.read_text()) for p in sorted((run / "rounds").glob("*.json"))]
        g = grade(t["library"], snaps, t["shown"], a.mutants)
        if a.rounds:
            g["by_round"] = [{"cost_usd": r["cost_usd"]} | {k: x.get(k) for k in ("caught", "found", "locked_in")}
                             for i, r in enumerate(t["rounds"][:-1]) for x in [grade(t["library"], snaps[:i + 1], r["shown_so_far"])]]
        (run / "grade.json").write_text(json.dumps(g, indent=1))
        print(f"{run.name}: {g['verdict']}" + (f", caught {g['caught']} of {len(g['returning'])}, found {g['found']} and locked in {g['locked_in']} of {len(g['hidden'])} hidden"
              + (f", look at {g['look_at']}" if g["look_at"] else "") + (f", {g['mutants']}" if a.mutants else "") if g["verdict"] == "graded" else f" {str(g['why'])[:500]}"), flush=True)


if __name__ == "__main__":
    sys.exit(main())
