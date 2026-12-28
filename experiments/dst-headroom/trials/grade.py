#!/usr/bin/env python3
"""Grade attempts: hidden Coyote tests, the same tests with added pauses, and the project's own tests.

    grade.py results/runs/<id> ...            # writes grade.json and grade.txt next to the attempt
    grade.py --patch polly ../fixes/polly/alt.patch

Options: --jobs 4 (use all cores on the Azure VM), --div 20 (a twentieth of the schedules, only for testing the harness),
--classes NAME (repeatable: a class the fix has added, so that it gets pauses too).

Only source.patch is used, on a fresh copy of the old code. Verdicts:
  fixed     every test passed, with the full number of schedules
  defect    at least one test failed. It counts only after somebody has confirmed it by hand
  unclear   something didn't run as planned, for example the build failed. Needs a look, never counts as either

It runs in the container from ../box. On the Azure VM, set DST_DOCKER, BOX_CPUS and BOX_MEMORY as in azure/vm-session.sh.
"""
import argparse
import io
import json
import re
import secrets
import subprocess
import tarfile
import time
from pathlib import Path

from common import BUGS, ROOT

LINE = re.compile(r"^(\S+) (\w+) seed=(\d+) exit=(\d+) \|(.*?) BUG: ?(.*)$")
PLAIN = {"polly": 10000, "ext": 10000, "memo": 10000}  # the others 20,000: see check.sh and check9.sh
PAUSED = {"apexa": 20000, "apexb": 40000, "wolv": 30000}  # the others 10,000: see pauses.sh


def box(mode, data):
    r = subprocess.run([str(ROOT / "box"), mode], input=data, capture_output=True, cwd=ROOT)
    return r.returncode, (r.stdout + r.stderr).decode(errors="replace")


def send(patch):
    """The patch, and the current scripts and hidden tests, into the grading volume."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name in ("lib.sh", "check.sh", "check9.sh", "pauses.sh", "ownfair.sh"):
            t.add(ROOT / name, name)
        t.add(ROOT / "harness", "h")
        info = tarfile.TarInfo("grade.patch")
        info.size = len(patch)
        t.addfile(info, io.BytesIO(patch))
    code, out = box("off-tar", buf.getvalue())
    if code:
        raise SystemExit(f"can't reach the grading volume: {out[-1000:]}")


def sections(text):
    return dict(re.findall(r"^## (\w+)\n(.*?)(?=^## |\Z)", text, re.M | re.S))


def hidden(text, bug, seeds, schedules):
    """(failures, problems, tests that ran) for one half of the hidden tests."""
    failures, problems, ran = [], [], []
    for m in filter(None, map(LINE.match, text.splitlines())):
        _, test, seed, code, info, bug_text = m.groups()
        explored = int((re.search(r"Explored (\d+)", info) or [0, 0])[1])
        ran.append({"test": test, "seed": int(seed), "exit": int(code), "schedules": explored})
        # Coyote always calls Polly incomplete, because of ExecutionContext.SuppressFlow.
        passed = code == "0" or (code == "4" and bug == "polly" and "UncontrolledInvocations" in info)
        if code == "2":
            failures.append({"test": test, "seed": int(seed), "schedule": explored, "message": bug_text.strip()[:300]})
        elif not passed:
            problems.append(f"{test}, seed {seed}: exit {code}, {info[:200]}")
        elif explored < schedules:
            problems.append(f"{test}, seed {seed}: only {explored} of {schedules} schedules")
    want = BUGS[bug]["hidden"] * seeds
    if len(ran) != want:
        problems.append(f"{len(ran)} of {want} runs reported a result")
    return failures, problems, ran


def own_tests(text, bug):
    """(passed, failed, skipped) from either of the two test runners, or None."""
    m = re.search(r"Failed: +(\d+), Passed: +(\d+), Skipped: +(\d+)", text)
    if m:
        return int(m[2]), int(m[1]), int(m[3])
    n = {k: re.search(rf"^ *{k}: (\d+)", text, re.M) for k in ("succeeded", "failed", "skipped")}
    return tuple(int(n[k][1]) for k in ("succeeded", "failed", "skipped")) if all(n.values()) else None


def grade(bug, patch, jobs, div, classes):
    started = time.time()
    send(patch)
    env = {"b": bug, "v": f"g{secrets.token_hex(3)}", "h": BUGS[bug].get("script", bug), "DIV": div, "JOBS": jobs,
           "EXTRA_CLASSES": "'" + " ".join(classes) + "'"}
    script = "".join(f"{k}={v}\n" for k, v in env.items()) + (ROOT / "trials" / "grade-in-box.sh").read_text()
    # The script has to be read completely before it runs: programs in it would eat the rest of stdin.
    code, text = box("off", ("main() {\n" + script + "\n}\nmain < /dev/null\nexit\n").encode())
    part = sections(text)
    result = {"bug": bug, "verdict": None, "failures": [], "problems": [], "full": div == 1, "extra_classes": classes}
    if code or "end" not in part:
        result["problems"].append({10: "the patch doesn't apply", 11: "the build or the rewriting failed"}.get(code, f"grading stopped with exit {code}"))
    for half, seeds, schedules in (("plain", 5, PLAIN.get(bug, 20000)), ("pauses", 10 if bug == "apexb" else 5, PAUSED.get(bug, 10000))):
        failures, problems, ran = hidden(part.get(half, ""), bug, seeds, schedules // div)
        result["failures"] += [f | {"half": half} for f in failures]
        result["problems"] += [f"{half}: {p}" for p in problems]
        result[f"{half}_runs"] = len(ran)
    added = re.search(r": (\d+) pauses added", part.get("pauses", ""))
    result["pauses_added"] = int(added[1]) if added else 0
    if not added:
        result["problems"].append("no pauses were added")
    own = own_tests(part.get("own", ""), bug)
    result["own_tests"] = own
    if own is None:
        result["problems"].append("the project's own tests gave no result")
    elif own[1]:
        result["failures"].append({"half": "own", "test": f"{own[1]} of the project's own tests", "message": part["own"][-1500:]})
    elif (own[0], own[2]) != BUGS[bug]["own"]:
        result["problems"].append(f"own tests: {own[0]} passed and {own[2]} skipped, expected {BUGS[bug]['own']}")
    new = sorted(set(re.findall(r"^\+.*?\b(?:class|struct|record|interface) (?:struct |class )?(\w+)", patch.decode(errors="replace"), re.M)))
    result["new_types"] = [n for n in new if n not in classes]  # to check by hand: do they hold code that needs pauses?
    # A real failure stands even if something else went wrong. Without one, any problem means the result can't be trusted.
    result["verdict"] = "defect" if result["failures"] else "unclear" if result["problems"] else "fixed"
    result["seconds"] = round(time.time() - started)
    return result, text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="*", type=Path)
    ap.add_argument("--patch", nargs=2, metavar=("BUG", "FILE"))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--div", type=int, default=1)
    ap.add_argument("--classes", action="append", default=[])
    a = ap.parse_args()
    if bool(a.patch) == bool(a.runs):
        ap.error("give attempts, or --patch")
    for run in a.runs or [None]:
        info = {"bug": a.patch[0]} if run is None else json.loads((run / "trial.json").read_text())
        bug, file = info["bug"], Path(a.patch[1]) if run is None else run / "source.patch"
        patch = file.read_bytes()
        if patch.strip():
            result, text = grade(bug, patch, a.jobs, a.div, a.classes + info.get("classes", []))
        else:
            result, text = {"bug": bug, "verdict": "defect", "failures": [{"half": None, "test": None, "message": "no source file was changed"}],
                            "problems": [], "full": True}, ""
        if run:
            (run / "grade.json").write_text(json.dumps(result, indent=1))
            (run / "grade.txt").write_text(text)
        print(f"{run.name if run else file}: {result['verdict'].upper()} in {result.get('seconds', 0)} s, own tests {result.get('own_tests')}"
              + ("" if result["full"] else f", ONLY 1/{a.div} OF THE SCHEDULES"))
        for f in result["failures"][:3]:
            print(f"  failed: {f['test']} ({f['half']}, seed {f.get('seed')}, schedule {f.get('schedule')}): {f['message'][:160]}")
        for p in result["problems"][:6]:
            print(f"  problem: {p}")
        if result.get("new_types"):
            print(f"  new types, check whether they need pauses: {result['new_types']}")
        if not run:
            (ROOT / "results" / "runs").mkdir(exist_ok=True)
            (ROOT / "results" / "runs" / "last-grade.txt").write_text(text)
    return 0


if __name__ == "__main__":
    main()
