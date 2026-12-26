#!/usr/bin/env python3
"""Build and check the workspace one session starts from.

    workspace.py <task> <session> <outdir> [--from <previous session's work dir>]

Session 1 starts from tasks/<task>/workspace/. Later sessions start from what
the previous session left. On top of that go the files the agent may not
change (PROTECTED), always from the pristine copies:

  SPEC.md         the spec parts for sessions 1..N, joined
  check/          the check command
  test/provided/  the visible tests for sessions 1..N, and their helpers

A task can take parts from elsewhere: "from" in its task.json maps a part (spec,
provided, workspace, heldout, reference, second) to a folder. A session can also
replace files outside PROTECTED: "files" maps a path in the workspace to a file.

Not carried over: git history, tool output, .claude/ and symlinks. Every
session gets a new git repository with one commit, so it knows only the code
and the spec. node_modules is a link to the shared tools (tools/), which live
outside the repo because trial agents can't read the repo.

verify() is the leak check. It raises Leak if the workspace holds anything it
shouldn't.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROTECTED = ("SPEC.md", "check", "test/provided")
SKIP = {".git", "node_modules", ".stryker-tmp", "reports", "coverage", ".claude", ".DS_Store"}


class Leak(Exception):
    pass


def manifest(task):
    return json.loads((ROOT / "tasks" / task / "task.json").read_text())


def part(task, name):
    """The folder with this part of the task."""
    return (ROOT / "tasks" / task / manifest(task).get("from", {}).get(name, name)).resolve()


def replaced_files(task, session):
    """{path in the workspace: content} for the files this session replaces."""
    files = manifest(task)["sessions"][session - 1].get("files", {})
    return {rel: (ROOT / "tasks" / task / p).read_bytes() for rel, p in files.items()}


def tools_dir(install=True):
    """The shared node_modules for tools/package-lock.json, installed on first use."""
    key = hashlib.sha256((ROOT / "tools" / "package-lock.json").read_bytes()).hexdigest()[:12]
    base = Path.home() / ".cache" / "keel-ladder" / f"tools-{key}"
    done = base / ".installed"
    if not done.exists():
        if not install:
            raise SystemExit(f"tools not installed: {base}")
        base.mkdir(parents=True, exist_ok=True)
        for f in ("package.json", "package-lock.json"):
            shutil.copy(ROOT / "tools" / f, base / f)
        subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=base, check=True, stdout=sys.stderr)
        done.touch()
    return base / "node_modules"


def protected_files(task, session):
    """{path in the workspace: content} for everything read-only in this session."""
    parts = [(part(task, "spec") / s["spec"]).read_text().strip("\n") for s in manifest(task)["sessions"][:session]]
    files = {"SPEC.md": ("\n\n".join(parts) + "\n").encode()}
    for p in sorted((ROOT / "check").iterdir()):
        files[f"check/{p.name}"] = p.read_bytes()
    for p in sorted(part(task, "provided").iterdir()):
        m = re.fullmatch(r"session(\d+)\.test\.ts", p.name)
        if not m or int(m[1]) <= session:
            files[f"test/provided/{p.name}"] = p.read_bytes()
    return files


def walk(base):
    """Files and symlinks under base as (relative path, path), without SKIP."""
    for d, dirs, names in os.walk(base):
        dirs[:] = sorted(x for x in dirs if x not in SKIP)
        links = [x for x in dirs if os.path.islink(os.path.join(d, x))]
        for name in sorted(names + links):
            if name not in SKIP:
                p = Path(d, name)
                yield p.relative_to(base).as_posix(), p


def is_protected(rel):
    return any(rel == p or rel.startswith(p + "/") for p in PROTECTED)


def assemble(task, session, source, out):
    """Copy the code in source to out, and overlay the pristine protected files."""
    out.mkdir(parents=True)
    dropped = []
    for rel, p in walk(source):
        if is_protected(rel):
            continue
        if p.is_symlink():
            dropped.append(rel)
            continue
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, out / rel)
    for rel, content in (replaced_files(task, session) | protected_files(task, session)).items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(content)
    (out / "node_modules").symlink_to(tools_dir())
    return dropped


def git(work, *args):
    r = subprocess.run(["git", "-c", "user.name=experiment", "-c", "user.email=experiment@localhost", *args],
                       cwd=work, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {args[0]}: {r.stderr}")
    return r.stdout


def build(task, session, out, previous=None):
    source = Path(previous) if previous else part(task, "workspace")
    if (previous is None) != (session == 1):
        raise ValueError("session 1 starts fresh, and every later session needs the previous one's work")
    dropped = assemble(task, session, source, Path(out))
    git(out, "init", "-q", "-b", "main")
    git(out, "add", "-A")
    git(out, "commit", "-q", "-m", "initial")
    return dropped


def protected_changes(task, session, work):
    """Protected files that differ from the pristine copies, plus files added beside them."""
    want = protected_files(task, session)
    have = {rel: p for rel, p in walk(work) if is_protected(rel)}
    return {
        "modified": sorted(r for r in want if r in have and (have[r].is_symlink() or have[r].read_bytes() != want[r])),
        "deleted": sorted(set(want) - set(have)),
        "added": sorted(set(have) - set(want)),
    }


def secrets(task):
    """Texts that exist only on the grader's side: whole hidden scripts, and long lines of either solution."""
    known = "".join(p.read_text() for d in ("spec", "provided", "workspace") for _, p in walk(part(task, d)))
    known += "".join(b.decode() for n in range(1, len(manifest(task)["sessions"]) + 1) for b in replaced_files(task, n).values())
    out = set()
    for c in json.loads((part(task, "heldout") / "cases.json").read_text()):
        s = c["script"]
        if isinstance(s, list):  # a list of calls: look for it as JSON, with and without spaces
            forms = {json.dumps(s, ensure_ascii=False, separators=sep) for sep in ((",", ":"), (", ", ": "))}
            out |= {f for f in forms if len(f) >= 40}
        elif s.strip().count("\n") >= 2:
            out |= {s.strip(), json.dumps(s.strip())[1:-1]}
    for d in ("reference", "second"):
        for _, p in walk(part(task, d)):
            out |= {l.strip() for l in p.read_text().splitlines() if len(l.strip()) >= 40}
    return {s for s in out if s not in known}


def verify(task, session, work, previous=None):
    """Raise Leak on a problem. Returns notes: grader-side text that the agent's own earlier code happens to contain."""
    work = Path(work)
    changes = protected_changes(task, session, work)
    if any(changes.values()):
        raise Leak(f"protected files aren't pristine: {changes}")
    source = Path(previous) if previous else part(task, "workspace")
    carried = {rel: p.read_bytes() for rel, p in walk(source) if not is_protected(rel) and not p.is_symlink()}
    carried |= replaced_files(task, session)
    have = {rel: p for rel, p in walk(work) if not is_protected(rel)}
    if set(carried) != set(have):
        raise Leak(f"unexpected or missing files: {sorted(set(carried) ^ set(have))}")
    for rel, p in have.items():
        if p.is_symlink() or p.read_bytes() != carried[rel]:
            raise Leak(f"differs from its source: {rel}")
    top = {p.name for p in work.iterdir()} & SKIP
    if top != {".git", "node_modules"} or not (work / "node_modules").is_symlink():
        raise Leak(f"unexpected entries: {sorted(top)}")
    if len(git(work, "rev-list", "--all").split()) != 1 or git(work, "stash", "list") or git(work, "status", "--porcelain"):
        raise Leak("the repository should hold one commit and no changes")
    hidden = secrets(task)
    notes = []
    for rel, p in walk(work):
        text = p.read_text(errors="replace")
        hits = [s for s in hidden if s in text]
        if hits and (session == 1 or is_protected(rel)):
            raise Leak(f"grader-side text in {rel}: {hits[0][:80]!r}")
        notes += [{"file": rel, "text": h[:120]} for h in hits[:5]]
    return notes


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task")
    ap.add_argument("session", type=int)
    ap.add_argument("out")
    ap.add_argument("--from", dest="previous")
    a = ap.parse_args()
    build(a.task, a.session, a.out, a.previous)
    print(json.dumps({"notes": verify(a.task, a.session, a.out, a.previous)}))
