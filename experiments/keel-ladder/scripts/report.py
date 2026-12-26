#!/usr/bin/env python3
"""Look at results.

    report.py                         # one line per session, all sequences
    report.py --failures <sequence>   # every hidden failure, for labelling defects by hand

--failures doesn't show the arm, so that labels can be given without knowing it.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workspace  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def table(results):
    for line in (results / "results.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["session"] == 1:
            print(f"\n{r['sequence']}  {r['task']}  {r['arm']}  {r['model']}  plan {r['plan']}")
        flags = [name for name, on in (("capped", r["capped"]), ("check failed", not r["check_pass"]),
                                       ("protected files changed", any(r["protected_changed"].values()))) if on]
        by = " ".join(f"{p}/{t}" for p, t in r["heldout_by_session"].values())
        print(f"  s{r['session']}  hidden {r['heldout_passed']}/{r['heldout_total']}  [{by}]  regressions {len(r['regressions'])}  "
              f"${r['cost_usd'] or 0:.2f}  {r['turns']} turns  src {r['code']['src_lines']}  own tests {r['code']['own_tests']}  "
              + ", ".join(flags))


def failures(results, sequence):
    seq_dir = results / "runs" / sequence
    task = json.loads((seq_dir / "sequence.json").read_text())["task"]
    cases = {c["id"]: c for c in json.loads((workspace.part(task, "heldout") / "cases.json").read_text())}
    seen = {}
    for d in sorted(p for p in seq_dir.glob("s[0-9]*") if (p / "grade.json").exists()):
        for f in json.loads((d / "grade.json").read_text())["heldout"]["failures"]:
            seen.setdefault(f["id"], {})[d.name] = f
    for cid, runs in seen.items():
        c, last = cases[cid], list(runs.values())[-1]
        print(f"\n## {cid}  [{' '.join(c['sections'])}] {c['why']}\nfailed after: {', '.join(runs)}")
        script = c["script"] if isinstance(c["script"], str) else json.dumps(c["script"], ensure_ascii=False)
        print("--- script\n" + (script.rstrip() if len(script) <= 3000 else "(long)"))
        if "expect" not in c:  # graded by a runner, which says what went wrong
            print("--- result\n" + (last["got"].strip() or f"exit {last['exit']}: {last['stderr'][-800:].strip()}")[:3000])
            continue
        print("--- expected\n" + c["expect"][-1500:].rstrip() + "\n--- got\n" + last["got"][-1500:].rstrip())
        if last["exit"] != 0:
            print(f"--- exit {last['exit']}\n{last['stderr'][-800:].rstrip()}")
    print(f"\n{len(seen)} cases failed at some point")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--failures")
    ap.add_argument("--results", type=Path, default=ROOT / "results")
    a = ap.parse_args()
    failures(a.results, a.failures) if a.failures else table(a.results)
