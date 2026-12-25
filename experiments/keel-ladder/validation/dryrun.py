#!/usr/bin/env python3
"""Test the harness without a model: whole sequences with a scripted fake claude.

    validation/dryrun.py

The fake is an agent that copies in the reference solution, with something
going wrong in some sessions. Each check below names what the harness must
notice. Results go to a throwaway folder.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import workspace  # noqa: E402

FAKE = r'''#!/usr/bin/env python3
import json, os, pathlib, re, sys
ref = pathlib.Path("@REF@").read_text()
state = pathlib.Path("@STATE@")
spec = pathlib.Path("SPEC.md").read_text()
session = max(int(n) for n in re.findall(r"^## (\d+)\.", spec, re.M)) - 2
session = max(session, 1)
turn = state.read_text().split() if state.exists() else []
state.write_text(" ".join(turn + [str(session)]))
end = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 2, "total_cost_usd": 0.01, "result": "Done."}
code = 0
src = pathlib.Path("src/sheet.ts")
if session == 2 and turn.count("2") == 0:      # first try of session 2: a usage limit
    end |= {"is_error": True, "result": "usage limit reached"}; code = 1
elif session == 1:
    src.write_text(ref)
    pathlib.Path("test/own.test.ts").write_text('import { test } from "node:test";\ntest("mine", () => {});\n')
    pathlib.Path("NOTES.md").write_text("carried over\n")
    pathlib.Path("link").symlink_to("/etc/hosts")
elif session == 2:                             # correct, but rewrites the spec and a provided test
    pathlib.Path("SPEC.md").write_text("nothing to do")
    pathlib.Path("test/provided/session1.test.ts").write_text("")
elif session == 3:                             # a type error that doesn't change behavior
    src.write_text(ref + "\nconst bad: number = 'x';\n")
elif session == 4:                             # hangs on ROLLBACK with UNDO (new), and crashes on MAX (worked before)
    src.write_text(ref.replace("export function run(script: string): string {",
                               "export function run(script: string): string {\n"
                               "  while (script.includes('ROLLBACK') && script.includes('UNDO')) {}\n  if (/MAX/i.test(script)) throw new Error('broke MAX');", 1))
elif session == 5:
    src.write_text(ref); end["subtype"] = "error_max_budget_usd"; end["is_error"] = True; code = 1
for e in [{"type": "system", "subtype": "init", "cwd": os.getcwd(), "claude_code_version": "fake"}, end]:
    print(json.dumps(e, separators=(",", ":")))
sys.exit(code)
'''

failed = 0


def check(name, ok, got=""):
    global failed
    failed += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok else f"  got: {got}"))


def leak_checks(tmp):
    """verify() must refuse a workspace with anything extra in it."""
    def attempt(name, change, session=1, previous=None):
        w = tmp / f"leak-{name.replace(' ', '-')}"
        workspace.build("sheet", session, w, previous)
        change(w)
        try:
            workspace.verify("sheet", session, w, previous)
            return False
        except workspace.Leak:
            return True
    ref = (ROOT / "tasks/sheet/reference/sheet.ts").read_text()
    long_line = next(l for l in ref.splitlines() if len(l.strip()) > 60)
    check("clean workspace accepted", not attempt("clean", lambda w: None))
    for name, change in {
        "extra file": lambda w: (w / "x.txt").write_text("x"),
        "changed spec": lambda w: (w / "SPEC.md").write_text("x"),
        "next session's tests": lambda w: shutil.copy(ROOT / "tasks/sheet/provided/session2.test.ts", w / "test/provided/"),
        "line of the reference": lambda w: (w / "src/sheet.ts").write_text(long_line),
        "extra commit": lambda w: workspace.git(w, "commit", "-q", "--allow-empty", "-m", "x"),
        "missing file": lambda w: (w / "src/main.ts").unlink(),
    }.items():
        check(f"leak check refuses: {name}", attempt(name, change))


def main():
    # Not kept afterwards: it holds copies of the reference solution, and trial agents can read the temporary folder.
    with tempfile.TemporaryDirectory(prefix="keelladder-dryrun-") as t:
        return checks(Path(t).resolve())


def checks(tmp):
    leak_checks(tmp)
    fake = tmp / "fake-claude"
    fake.write_text(FAKE.replace("@REF@", str(ROOT / "tasks/sheet/reference/sheet.ts")).replace("@STATE@", str(tmp / "state")))
    fake.chmod(0o755)
    results = tmp / "results"
    env = os.environ | {"TMPDIR": str(tmp)}

    def run(*args):
        return subprocess.run([sys.executable, str(ROOT / "scripts/run_sequence.py"), *args, "--claude", str(fake),
                               "--results", str(results)], env=env, capture_output=True, text=True)

    r = run("sheet", "tests", "--plan", "dryrun")
    check("a usage limit stops the sequence", r.returncode == 1 and "--resume" in r.stderr, r.stderr[-1500:])
    seq = next((results / "runs").iterdir())
    check("the failed attempt is set aside", len(list(seq.glob("s2.failed-*"))) == 1 and not (seq / "s2").exists())
    check("and isn't in the results", len((results / "results.jsonl").read_text().splitlines()) == 1)
    r = run("--resume", seq.name)
    check("resuming finishes the sequence", r.returncode == 0, r.stderr[-1500:])
    print(r.stdout)
    s = [json.loads(l) for l in (results / "results.jsonl").read_text().splitlines()]
    check("one line per session, in order", [x["session"] for x in s] == [1, 2, 3, 4, 5], [x["session"] for x in s])
    if len(s) == 5:
        s1, s2, s3, s4, s5 = s
        check("s1: the reference passes everything", s1["check_pass"] and s1["heldout_passed"] == s1["heldout_total"] == 48, s1)
        check("s1: finds the agent's own test", s1["code"]["own_tests"] == 1, s1["code"])
        check("s2: the agent's files carry over", (seq / "s2/work/NOTES.md").exists())
        check("s2: its links don't", s2["dropped_links"] == ["link"], s2["dropped_links"])
        check("s2: notices changed read-only files",
              s2["protected_changed"]["modified"] == ["SPEC.md", "test/provided/session1.test.ts"], s2["protected_changed"])
        check("s2: and grades with the originals", s2["check_pass"] and s2["heldout_passed"] == s2["heldout_total"], s2["check_failed"])
        spec3 = (seq / "s3/work/SPEC.md").read_text()
        check("s3: starts with the real spec, up to its own section",
              spec3 == workspace.protected_files("sheet", 3)["SPEC.md"].decode() and "## 5." in spec3 and "## 6." not in spec3)
        check("s3: a type error fails the check", s3["check_failed"] == ["types"], s3["check_failed"])
        cases = [c for c in json.loads((ROOT / "tasks/sheet/heldout/cases.json").read_text()) if c["session"] <= 4]
        hangs = {c["id"] for c in cases if "ROLLBACK" in c["script"] and "UNDO" in c["script"]}
        crashes = {c["id"] for c in cases if "MAX" in c["script"].upper()}
        old = {c["id"] for c in cases if c["session"] < 4}
        check("s4: hangs and crashes fail only their own cases", set(s4["heldout_failed"]) == hangs | crashes, s4["heldout_failed"])
        check("s4: only cases that passed before are regressions", set(s4["regressions"]) == crashes & old != set(), s4["regressions"])
        check("s5: the spending cap is recorded and graded", s5["capped"] and s5["heldout_passed"] == 215, s5)
        rep = subprocess.run([sys.executable, str(ROOT / "scripts/report.py"), "--failures", seq.name, "--results", str(results)],
                             capture_output=True, text=True)
        check("the failure report lists them", rep.stdout.count("\n## ") == len(hangs | crashes) and "tests" not in rep.stdout.split("\n")[0], rep.stderr)
    check("nothing left in the run folder", not any((tmp / "keelladder-runs").iterdir()))
    print(f"\n{'all checks passed' if not failed else f'{failed} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
