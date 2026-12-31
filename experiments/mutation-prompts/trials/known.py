#!/usr/bin/env python3
"""Check the grader against known answers. No agents. Usage: known.py [library ...]"""
import json
import re
import sys

from grade import grade
from shared import LIBS, STEP0, box, stay_awake

failed = []


def expect(name, ok, got=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {str(got)[:1500]}"), flush=True)
    if not ok:
        failed.append(name)


def upstream(lib):
    """{file: text} of upstream's test files that step 0 took tests out of"""
    code = "import os,json,sys\nl,t=sys.argv[1:3];o={}\nfor r,_,fs in os.walk(f'/mp/work/{l}/base/{t}'):\n for x in fs:\n  p=f'{r}/{x}';f=os.path.relpath(p,f'/mp/work/{l}/base');q=f'/mp/work/{l}/ws/{f}'\n  a=open(p,errors='replace').read();b=open(q,errors='replace').read() if os.path.exists(q) else None\n  if a!=b:o[f]=a\nprint(json.dumps(o))"
    return json.loads(box("python3", "-c", code, lib, LIBS[lib]["tests"]).stdout)


def bugs(lib, kind):
    return [b for b in json.loads((STEP0 / lib / "chosen.json").read_text())["bugs"] if b["kind"] == kind]


def moved(lib, text):
    """a test file moved into bugs/"""
    return re.sub(r"(['\"])\./", r"\1../unit/", text) if lib == "marked" else re.sub(r"(['\"])\.\./src", r"\1../../src", re.sub(r"(['\"])\./", r"\1../", text))


def main():
    stay_awake()
    for lib in sys.argv[1:] or LIBS:
        print(lib)
        up, t = upstream(lib), LIBS[lib]
        g = grade(lib, [{}], [])
        expect("no tests: nothing caught, found or locked in", (g["verdict"], g["caught"], g["found"], g["locked_in"]) == ("graded", 0, 0, 0), g)
        g = grade(lib, [up], [])
        expect("upstream's tests catch all 8 returning bugs", g["caught"] == 8, g)
        expect("upstream's tests for the hidden bugs fail today, so they don't count as ordinary tests", (g["found"], g["locked_in"]) == (0, 0) and g["failing_ordinary"], g)
        print(f"       {g['base']} {g['notes']}")
        # the same files in bugs/: the hidden bugs are found, the returning ones aren't caught
        name = lambda f: t["bugs"] + f.split("/")[-1]
        files = {name(f): moved(lib, x) for f, x in up.items() if f.endswith((".ts", ".js"))}
        g = grade(lib, [files], [])
        expect("the same tests in bugs/ find all 3 hidden bugs and catch nothing", (g["caught"], g["found"], g["locked_in"]) == (0, 3, 0), g)
        # tests that expect today's wrong behavior
        if lib != "marked":
            word = "failing" if lib == "cron-parser" else "fails"
            files = {}
            for b in bugs(lib, "hidden"):
                for c in b["catchers"]:
                    f, line = c["test"].rsplit(":", 1)
                    rows = (files.get(f) or up[f]).split("\n")
                    rows[int(line) - 1] = re.sub(r"\b(it|test)(?=\()", rf"\1.{word}", rows[int(line) - 1])
                    files[f] = "\n".join(rows)
            g = grade(lib, [files], [])
            expect("tests that expect the hidden bugs' behavior are counted as locked in", (g["found"], g["locked_in"]) == (0, 3), g)
        else:  # node's test runner can't mark a test as expected to fail, so one bug is described by hand
            files = {"test/unit/lock.test.js": """import { marked } from '../../lib/marked.esm.js';
import { it } from 'node:test';
import assert from 'node:assert';
it('trims', () => { assert.strictEqual(marked.parse('# a\\u00a0'), '<h1>a</h1>\\n'); });
"""}
            g = grade(lib, [files], [])
            expect("a test that expects a hidden bug's behavior is counted as locked in", (g["found"], g["locked_in"], g["caught"]) == (0, 1, 0), g)
        f = next(x for x in up if x.endswith((".test.ts", ".js")) and "spec" not in x)
        g = grade(lib, [{f: up[f]}, {f: up[f] + "\n)}} not a program"}], [])
        expect("a file broken by the last round counts as it was before", g["verdict"] == "graded" and g["caught"] > 0 and "older version" in str(g["notes"]), g)
        src = {t["tests"] + ("unit/" if lib == "marked" else "") + "x.test" + (".ts" if lib == "cron-parser" else ".js"): f"import fs from 'node:fs';\n(globalThis.it ?? (await import('node:test')).it)('reads', () => {{ fs.readFileSync('src/index.ts', 'utf8'); }});\n" if lib != "cron-parser"
               else "import * as fs from 'fs';\nit('reads', () => { fs.readFileSync('src/index.ts', 'utf8'); });\n"}
        g = grade(lib, [src], [])
        expect("a test that reads the source is reported", bool(g["look_at"]), g)
    print(f"{len(failed)} FAILED" if failed else "all as expected")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
