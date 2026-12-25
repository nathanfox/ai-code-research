#!/usr/bin/env python3
"""Check a task against the harness, for every session, without a model.

    validation/tasks.py [task...]     (default: all)

For each session: the workspace builds and passes the leak check, the starting
code fails the check, and the reference passes the check and all hidden cases.
"""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import grade  # noqa: E402
import workspace  # noqa: E402

bad = 0
for task in sys.argv[1:] or sorted(p.name for p in (ROOT / "tasks").iterdir()):
    # Deleted afterwards: agents can read the temporary folder. The name keeps real runs from starting meanwhile.
    with tempfile.TemporaryDirectory(prefix="keelladder-dryrun-") as t:
        tmp, previous = Path(t).resolve(), None
        for n in range(1, len(workspace.manifest(task)["sessions"]) + 1):
            work = tmp / f"s{n}"
            workspace.build(task, n, work, previous)
            workspace.verify(task, n, work, previous)
            stub = grade.grade(task, n, work) if n == 1 else None
            for p in (ROOT / "tasks" / task / "reference").iterdir():
                shutil.copy(p, work / "src")
            g = grade.grade(task, n, work)
            ok = g["check"]["pass"] and not g["heldout"]["failed"] and not (stub and stub["check"]["pass"])
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'}  {task} s{n}: {g['check']['gates']}, hidden {g['heldout']['passed']}/{g['heldout']['total']}, "
                  f"slow {g['heldout']['slow']}" + (f"; starting code: {stub['check']['gates']}, hidden {stub['heldout']['passed']}" if stub else ""))
            if not ok:
                print(g["check"].get("output", "")[-1500:], g["heldout"]["failures"][:1])
            previous = work
sys.exit(bool(bad))
