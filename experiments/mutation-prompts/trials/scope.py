#!/usr/bin/env python3
"""Choose the functions both arms are pointed at, and list the surviving mutants in them. No agents. Usage: scope.py [--write]

Targets: the functions that the fixes of the returning bugs changed. Decoys: those of the hidden bugs, then random other functions with a
surviving mutant, until there are as many decoys as targets. Functions under 5 lines count only if a fix changed nothing longer.
Prints how likely an attempt is to be shown a mutant that leads to a bug."""
import collections
import json
import random
import re
import sys

from shared import DATA, LIBS, STEP0, docker, box, order

SEED = 20261229


def touched(diff):
    """{file: lines of the workspace's source that the diff changes}"""
    out, f, n = collections.defaultdict(set), None, 0
    for line in diff.splitlines():
        if line.startswith("--- "):
            f = re.sub(r"^.*?(?=src/)", "", line.split()[1])
        elif line.startswith("+++ ") or line.startswith("diff "):
            pass
        elif line.startswith("@@"):
            n = int(re.match(r"@@ -(\d+)", line)[1])
        elif line.startswith("-"):
            out[f].add(n)
            n += 1
        elif line.startswith("+"):
            out[f].add(n)
        elif line.startswith(" "):
            n += 1
    return out


def survivors(lib):
    """Stryker's survivors, without the few that a second run showed to be dead."""
    d = json.loads((STEP0 / lib / "mutants.json").read_text())
    keep = {m["id"] for m in d["survivors"]}
    if lib == "immer":
        keep |= {x.split()[0] for x in open(STEP0 / lib / "disagree.log") if x.rstrip().endswith(" alive")}
    report = json.loads((STEP0 / lib / "mut/reports/mutation/mutation.json").read_text())["files"]
    ms = [m | {"file": f[f.index("src/"):], "source": x["source"]} for f, x in report.items() for m in x["mutants"] if m["id"] in keep]
    return ms, d["links"]


def build(lib):
    report = f"/mp/work/{lib}/mut/reports/mutation/mutation.json"
    r = box("node", "/mp/units.cjs", "/mp/work/cron-parser/base/node_modules/typescript", report)
    units = json.loads(r.stdout)

    def unit(file, line):
        c = [u for u in units if u["file"] == file and u["start"] <= line <= u["end"]]
        return min(c, key=lambda u: u["end"] - u["start"]) if c else None

    bugs = json.loads((STEP0 / lib / "chosen.json").read_text())["bugs"]
    length = lambda u: u["end"] - u["start"] + 1
    key = lambda u: (u["file"], u["name"], u["start"])
    of, chosen = {}, {}
    for b in bugs:
        us = {key(u): u for f, ns in touched(b["diff"]).items() for n in ns if (u := unit(f, n))}
        big = {k: u for k, u in us.items() if length(u) >= 5} or dict(sorted(us.items(), key=lambda x: -length(x[1]))[:1])
        assert big, b["commit"]
        of[b["commit"]] = [k[1] for k in big]
        for k, u in big.items():
            chosen.setdefault(k, u | {"why": b["kind"]})
            if b["kind"] == "returning":
                chosen[k]["why"] = "returning"
    ms, links = survivors(lib)
    for m in ms:
        u = unit(m["file"], m["location"]["start"]["line"])
        m["unit"] = key(u) if u else None
    targets = sum(u["why"] == "returning" for u in chosen.values())
    rng = random.Random(f"{SEED}-{lib}-scope")
    byname = {key(u): u for u in units}
    pool = sorted({m["unit"] for m in ms if m["unit"] and m["unit"] not in chosen and length(byname[m["unit"]]) >= 5})
    rng.shuffle(pool)
    while len(chosen) < 2 * targets:
        k = pool.pop()
        chosen[k] = byname[k] | {"why": "random"}
    where = sorted(chosen.values(), key=lambda u: (u["file"], u["start"]))
    inside = []
    for m in ms:
        if m["unit"] in chosen:
            s, e = m["location"]["start"], m["location"]["end"]
            rows = m["source"].split("\n")
            old = rows[s["line"] - 1][s["column"] - 1:e["column"] - 1] if s["line"] == e["line"] else \
                "\n".join([rows[s["line"] - 1][s["column"] - 1:], *rows[s["line"]:e["line"] - 1], rows[e["line"] - 1][:e["column"] - 1]])
            inside.append({"id": m["id"], "file": m["file"], "unit": list(m["unit"]), "start": s, "end": e, "old": old, "new": m["replacement"], "kind": m["mutatorName"]})
    return {"library": lib, "functions": where, "bugs": of, "mutants": inside, "links": {c: [x["id"] for x in v] for c, v in links.items()}}


if __name__ == "__main__":
    here = __file__.replace("scope.py", "units.cjs")
    docker("run", "--rm", "-i", "--network", "none", "--user", "1000:1000", "-v", "mpwork:/mp:nocopy", "mp-node", "tee", "/mp/units.cjs", input=open(here).read())
    odds = collections.defaultdict(dict)
    for lib in LIBS:
        s = build(lib)
        why = collections.Counter(u["why"] for u in s["functions"])
        ids = {m["id"] for m in s["mutants"]}
        reach = [c for c, v in s["links"].items() if ids & set(v)]
        print(f"{lib}: {len(s['functions'])} functions {dict(why)}, {sum(u['end'] - u['start'] + 1 for u in s['functions'])} lines, {len(ids)} surviving mutants in them, {len(reach)} of 8 returning bugs reachable")
        for u in s["functions"]:
            print(f"    {u['why']:9} {u['file']}:{u['start']}-{u['end']} {u['name']}  ({sum(tuple(m['unit']) == (u['file'], u['name'], u['start']) for m in s['mutants'])})")
        for k in (10, 20, 30, 50, 100):
            hits = [sum(bool({m["id"] for m in order(s, r)[:k]} & set(v)) for v in s["links"].values()) for r in range(300)]
            odds[k][lib] = sum(hits) / len(hits)
        if "--write" in sys.argv:
            (DATA / f"{lib}.scope.json").write_text(json.dumps(s, indent=1))
            report = json.loads((STEP0 / lib / "mut/reports/mutation/mutation.json").read_text())["files"]
            (DATA / f"{lib}.source.json").write_text(json.dumps({f[f.index("src/"):]: x["source"] for f, x in report.items()}))
    print("expected number of the 24 returning bugs for which at least one mutant that leads to them is shown:")
    for k, v in odds.items():
        print(f"  {k:3} shown: {sum(v.values()):4.1f}  ", {a: round(b, 1) for a, b in v.items()})
