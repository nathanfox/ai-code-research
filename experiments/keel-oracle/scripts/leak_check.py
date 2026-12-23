#!/usr/bin/env python3
"""Check a trial workspace for leaked answer material before an agent sees it.

    leak_check.py <task> <condition> <workdir> [--rundir <dir>]

dst-raft lost a pilot to a `patch` backup file that held the clean code
(experiments/dst-raft README, pilot 6). This check runs on every workspace
before its trial starts, and the trial is aborted if it fails. It checks:

  1. files: every file is either TASK.md or an exact copy of the task's
     pristine workspace/ file at the same path. Nothing extra, nothing missing.
  2. TASK.md is exactly the rendered prompt for this task and condition.
  3. no line of the reference solution appears anywhere, except text the
     shipped src/ already contains (a stub's error class and signature, or
     the unchanged parts of a fix task's buggy code).
  4. no held-out-only value appears anywhere: string arguments and expected
     values of the held-out cases (>= 4 characters), and integers of 5 or
     more digits, that aren't already in the visible material.
  5. no backup, patch or editor files (*.orig, *.rej, *~, *.bak, *.swp,
     *.patch, *.diff) and no symlinks.
  6. git: exactly one commit, one branch, no stash, no tags, and no objects
     that the commit doesn't reach (a dangling blob could hold anything).
  7. with --rundir: the run directory holds only work/, tmp/ (empty),
     settings.json and oracle-lock.json.

Prints JSON {"clean": bool, "problems": [...], "info": {...}}; exits 1 if not clean.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKUP = re.compile(r"(\.orig|\.rej|~|\.bak|\.swp|\.swo|\.patch|\.diff)$")


def walk(base: Path, skip_git=True):
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(base).as_posix()
        if skip_git and (rel == ".git" or rel.startswith(".git/")):
            continue
        yield rel, p


def leaves(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from leaves(v)
        # Graph inputs: keys are task names.
        for k in x:
            if not k.startswith("$"):
                yield k
    elif isinstance(x, list):
        for v in x:
            yield from leaves(v)
    else:
        yield x


def git(work, *args):
    return subprocess.run(["git", *args], cwd=work, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("condition")
    ap.add_argument("workdir")
    ap.add_argument("--rundir")
    a = ap.parse_args()
    tdir = ROOT / "tasks" / a.task
    pristine = tdir / "workspace"
    work = Path(a.workdir)
    problems, info = [], {}

    # 1. Files.
    want = {rel: p for rel, p in walk(pristine) if p.is_file()}
    have = {rel: p for rel, p in walk(work) if p.is_file() or p.is_symlink()}
    for rel in sorted(set(have) - set(want) - {"TASK.md"}):
        problems.append(f"unexpected file: {rel}")
    for rel in sorted(set(want) - set(have)):
        problems.append(f"missing file: {rel}")
    for rel in sorted(set(want) & set(have)):
        if have[rel].is_symlink() or have[rel].read_bytes() != want[rel].read_bytes():
            problems.append(f"differs from the pristine task: {rel}")

    # 2. TASK.md.
    rendered = subprocess.run([sys.executable, str(ROOT / "templates" / "render.py"), str(tdir / "task.json"), a.condition],
                              capture_output=True, text=True, check=True).stdout
    if "TASK.md" not in have:
        problems.append("missing TASK.md")
    elif have["TASK.md"].read_text() != rendered:
        problems.append("TASK.md is not the rendered prompt for this condition")

    texts = {}
    for rel, p in have.items():
        if p.is_file() and not p.is_symlink():
            try:
                texts[rel] = p.read_text()
            except UnicodeDecodeError:
                problems.append(f"binary file: {rel}")

    # 3. Reference lines.
    stub = "\n".join(p.read_text() for p in (pristine / "src").glob("*.ts"))
    stub_lines = {line.strip() for line in stub.splitlines()}
    ref_lines = set()
    for p in (tdir / "reference").glob("*.ts"):
        for line in p.read_text().splitlines():
            s = line.strip()
            # Anything already in the shipped src/ (a stub, or a fix task's buggy
            # code, which is itself checked to be pristine) isn't a leak.
            if len(s) >= 16 and s not in stub_lines and s not in stub:
                ref_lines.add(s)
    info["reference_lines_checked"] = len(ref_lines)
    for rel, t in texts.items():
        hits = [s for s in ref_lines if s in t]
        if hits:
            problems.append(f"reference solution line in {rel}: {hits[0]!r}")

    # 4. Held-out-only values.
    cases = json.loads((tdir / "heldout" / "cases.json").read_text())["cases"]
    visible = "\n".join(p.read_text() for rel, p in want.items())
    markers, overlap = set(), set()
    for c in cases:
        for x in leaves([c["args"], c["expect"], c.get("wrong")]):
            if isinstance(x, str) and len(x) >= 4:
                s = x
            elif isinstance(x, int) and not isinstance(x, bool) and abs(x) >= 10_000:
                s = str(x)
            else:
                continue
            forms = {s, json.dumps(s)[1:-1]}
            if any(f in visible for f in forms):
                overlap.add(s)
            else:
                markers |= forms
    info["heldout_markers_checked"] = len(markers)
    info["heldout_values_also_visible"] = sorted(overlap)[:40]
    for rel, t in texts.items():
        hits = sorted(m for m in markers if m in t)
        if hits:
            problems.append(f"held-out value in {rel}: {hits[:3]}")
    for word in ("heldout", "held-out-runner", "cases.json", "reference/", "evaluate.py"):
        for rel, t in texts.items():
            if word in t:
                problems.append(f"harness name {word!r} in {rel}")

    # 5. Backups and symlinks, including inside .git.
    for rel, p in walk(work, skip_git=False):
        if p.is_symlink():
            problems.append(f"symlink: {rel}")
        elif not rel.startswith(".git/") and BACKUP.search(rel):
            problems.append(f"backup or patch file: {rel}")

    # 6. Git.
    if not (work / ".git").is_dir():
        problems.append("no git repository")
    else:
        commits = git(work, "rev-list", "--all").stdout.split()
        if len(commits) != 1:
            problems.append(f"expected 1 commit, found {len(commits)}")
        refs = git(work, "for-each-ref", "--format=%(refname)").stdout.split()
        if len(refs) != 1 or not refs[0].startswith("refs/heads/"):
            problems.append(f"unexpected refs: {refs}")
        if git(work, "stash", "list").stdout.strip():
            problems.append("git stash is not empty")
        reachable = {line.split()[0] for line in git(work, "rev-list", "--objects", "--all").stdout.splitlines()}
        every = {line.split()[0] for line in git(work, "cat-file", "--batch-all-objects", "--batch-check").stdout.splitlines()}
        if every - reachable:
            problems.append(f"{len(every - reachable)} unreachable git objects")
        info["git_objects"] = len(every)
        dirty = git(work, "status", "--porcelain").stdout.strip()
        if dirty:
            problems.append(f"uncommitted changes: {dirty.splitlines()[:3]}")

    # 7. Run directory.
    if a.rundir:
        rd = Path(a.rundir)
        names = sorted(p.name for p in rd.iterdir())
        extra = set(names) - {"work", "tmp", "settings.json", "oracle-lock.json"}
        if extra:
            problems.append(f"unexpected entries in the run directory: {sorted(extra)}")
        if (rd / "tmp").exists() and any((rd / "tmp").iterdir()):
            problems.append("run directory tmp/ is not empty")

    print(json.dumps({"clean": not problems, "problems": problems, "info": info}))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
