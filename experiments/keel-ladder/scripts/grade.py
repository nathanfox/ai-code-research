#!/usr/bin/env python3
"""Grade what a session left behind. Grader-side only: agents never see this.

    grade.py <task> <session> <work dir>      # prints JSON

- check:     the harness's own run of `npm run check`, with pristine protected files
- heldout:   every hidden case of sessions 1..N, each in its own process, so one
             hang or crash costs one case. If task.json names a "runner", it is
             given the case and prints "pass" or what went wrong. Otherwise the
             program ("entry") is given the script, and its output is compared
- protected: whether the agent changed the read-only files
- code:      size of src/ and of the agent's own tests

The agent's code runs under sandbox-exec: no network, no writes outside a
scratch folder, and no reads of this repository or of Claude's data.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workspace  # noqa: E402

ROOT = workspace.ROOT
REPO = ROOT.parent.parent
CASE_TIMEOUT_S = {"entry": 20, "runner": 60}  # the sheet spec says "within a few seconds"; a runner makes thousands of runs
SLOW_S = 5


def profile(scratch):
    return f"""(version 1)
(allow default)
(deny network*)
(allow network* (local ip "localhost:*"))
(deny file-write*)
(allow file-write* (subpath "{scratch}") (literal "/dev/null") (regex #"^/dev/fd/") (regex #"^/dev/tty"))
(deny file-read* (subpath "{REPO}") (subpath "{Path.home()}/.claude"))
"""


def run_group(cmd, timeout, **kw):
    """subprocess.run with a timeout that also stops everything the command started. None = timed out."""
    p = subprocess.Popen(cmd, start_new_session=True, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        return None, b"", f"timed out after {timeout} s".encode()
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)  # after a normal exit too: nothing may keep running in the background
        except (ProcessLookupError, PermissionError):
            pass
        p.wait()


def sandboxed(scratch, args, cwd, stdin="", timeout=300):
    env = {"PATH": os.environ["PATH"], "HOME": str(scratch), "TMPDIR": f"{scratch}/tmp"}
    with tempfile.TemporaryFile() as f:
        f.write(stdin.encode())
        f.seek(0)
        code, out, err = run_group(["sandbox-exec", "-p", profile(scratch), *args], timeout, cwd=cwd, env=env, stdin=f,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return code, out.decode(errors="replace"), err.decode(errors="replace")


def run_case(case, scratch, tree, task):
    start = time.time()
    if "runner" in task:
        code, out, err = sandboxed(scratch, ["node", "../runner.ts", f"{tree}/src/store.ts"], tree, json.dumps(case),
                                   CASE_TIMEOUT_S["runner"])
        ok = out.strip().split("\n")[-1] == "pass"
    else:
        code, out, err = sandboxed(scratch, ["node", task["entry"]], tree, case["script"], CASE_TIMEOUT_S["entry"])
        ok = out == case["expect"]
    seconds = round(time.time() - start, 1)
    r = {"id": case["id"], "session": case["session"], "pass": ok, "seconds": seconds}
    if not r["pass"]:
        r |= {"exit": code, "got": out[-20000:], "stderr": err[-2000:]}
    return r


def heldout(task, session, scratch, tree):
    settings = workspace.manifest(task)
    if "runner" in settings:
        shutil.copy(workspace.part(task, "heldout") / Path(settings["runner"]).name, scratch / "runner.ts")
        (scratch / "package.json").write_text('{"type": "module"}')
    cases = [c for c in json.loads((workspace.part(task, "heldout") / "cases.json").read_text())
             if c["session"] <= session]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda c: run_case(c, scratch, tree, settings), cases))
    # A timeout or two may only mean the machine was busy: run those again, one at a time.
    timeouts = [i for i, r in enumerate(results) if not r["pass"] and r["exit"] is None]
    if len(timeouts) <= 3:
        for i in timeouts:
            results[i] = run_case(cases[i], scratch, tree, settings) | {"retried": True}
    return {
        "total": len(results), "passed": sum(r["pass"] for r in results),
        "by_session": {str(s): [sum(r["pass"] for r in results if r["session"] == s),
                                sum(r["session"] == s for r in results)] for s in range(1, session + 1)},
        "failed": [r["id"] for r in results if not r["pass"]],
        "slow": [r["id"] for r in results if r["seconds"] > SLOW_S],
        "failures": [r for r in results if not r["pass"]],
    }


def size(work):
    def lines(paths):
        return sum(1 for p in paths for l in p.read_text(errors="replace").splitlines()
                   if l.strip() and not l.strip().startswith("//"))
    files = [(rel, p) for rel, p in workspace.walk(work) if rel.endswith((".ts", ".js", ".mjs")) and not p.is_symlink()]
    own = [p for rel, p in files if rel.startswith("test/") and not workspace.is_protected(rel)]
    return {
        "src_lines": lines(p for rel, p in files if rel.startswith("src/")),
        "own_test_files": len(own), "own_test_lines": lines(own),
        "own_tests": sum(len(re.findall(r"^\s*(?:test|it)\(", p.read_text(errors="replace"), re.M)) for p in own),
        "uses_fast_check": any("fast-check" in p.read_text(errors="replace") for p in own),
    }


def grade(task, session, work):
    work = Path(work)
    with tempfile.TemporaryDirectory() as t:
        scratch = Path(t).resolve()
        (scratch / "tmp").mkdir()
        tree = scratch / "work"
        workspace.assemble(task, session, work, tree)
        start = time.time()
        code, out, err = sandboxed(scratch, ["node", "check/run.ts"], tree)
        check = {"pass": code == 0, "gates": dict(re.findall(r"^(?:PASS|FAIL)  (\w+): (.*)$", out, re.M)),
                 "failed": re.findall(r"^FAIL  (\w+):", out, re.M), "seconds": round(time.time() - start, 1)}
        if code is None:
            check["failed"].append("timeout")
        if code != 0:
            check["output"] = (out + err)[-6000:]
        return {"check": check, "heldout": heldout(task, session, scratch, tree),
                "protected": workspace.protected_changes(task, session, work), "code": size(work)}


if __name__ == "__main__":
    print(json.dumps(grade(sys.argv[1], int(sys.argv[2]), sys.argv[3]), indent=1))
