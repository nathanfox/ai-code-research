#!/usr/bin/env python3
"""Record and check hashes of the files the agent isn't meant to change.

    oracle.py record <workdir> <manifest.json> <lang>
    oracle.py check  <workdir> <manifest.json>       # prints JSON

Stage 3a has no oracle lock: nothing is read-only and the prompt says
nothing about it. The grader always uses the pristine copies of these files
anyway; this only records whether the agent edited them.

  ts  SPEC.md, package.json, test/*
  mb  SPEC.md, moon.mod, *_test.mbt shipped with the task
  both  TASK.md, MOONBIT_GUIDE.md (if present)
"""
import hashlib
import json
import sys
from pathlib import Path


def protected(work: Path, lang):
    names = ["SPEC.md", "TASK.md", "MOONBIT_GUIDE.md"]
    if lang == "ts":
        names += ["package.json"] + [p.relative_to(work).as_posix() for p in sorted((work / "test").rglob("*")) if p.is_file()]
    else:
        names += ["moon.mod"] + [p.name for p in sorted(work.glob("*_test.mbt"))]
    return [n for n in names if (work / n).is_file()]


def sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    cmd, work, manifest = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if cmd == "record":
        files = {n: sha(work / n) for n in protected(work, sys.argv[4])}
        manifest.write_text(json.dumps({"lang": sys.argv[4], "files": files}, indent=1) + "\n")
        return 0
    m = json.loads(manifest.read_text())
    modified = sorted(n for n, h in m["files"].items() if (work / n).is_file() and sha(work / n) != h)
    deleted = sorted(n for n in m["files"] if not (work / n).is_file())
    print(json.dumps({"changed": bool(modified or deleted), "modified": modified, "deleted": deleted}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
