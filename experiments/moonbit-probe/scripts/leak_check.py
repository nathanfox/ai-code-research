#!/usr/bin/env python3
"""Check a trial workspace for leaked material before an agent sees it.

    leak_check.py <task> <arm> <workdir> [--rundir <dir>]

Ported from keel-oracle's leak check, with MoonBit's extra hazards:

  1. files: exactly the task's pristine <lang>/workspace/ files, TASK.md, and
     for mb-docs only, MOONBIT_GUIDE.md (byte-identical to the stored guide).
     Nothing extra, nothing missing.
  2. TASK.md is exactly the rendered prompt for this task and arm.
  3. no vendor guidance outside mb-docs: no AGENTS.md, CLAUDE.md, SKILL.md or
     guide file, and no line of the guide in any file of an mb-bare or ts
     workspace (`moon new` writes an AGENTS.md; the fixtures must not).
  4. no build output or caches: _build/, .mooncakes/, target/, node_modules/,
     *.mbti, *.wasm (fixture authoring leaves these behind).
  5. no line of either language's reference solution, except text the
     shipped code already contains (a stub's declarations, or a fix
     variant's buggy code).
  6. no held-out-only value: strings of 4+ characters and integers of 5+
     digits from the held-out cases that aren't in the visible material.
     No harness names (zz_grader_runner, mb_heldout, cases.json, ...).
  7. no backup, patch or editor files, and no symlinks.
  8. git: exactly one commit, one branch, no stash, no tags, no unreachable
     objects, nothing uncommitted.
  9. with --rundir: the run directory holds only work/, tmp/ (empty),
     settings.json and oracle.json.

Prints JSON {"clean": bool, "problems": [...], "info": {...}}; exits 1 if not clean.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "templates"))
import render  # noqa: E402

BACKUP = re.compile(r"(\.orig|\.rej|~|\.bak|\.swp|\.swo|\.patch|\.diff)$")
BUILD = re.compile(r"(^|/)(_build|\.mooncakes|target|node_modules|\.moonagent)(/|$)|\.(mbti|wasm)$")
VENDOR = {"AGENTS.md", "CLAUDE.md", "SKILL.md", "GEMINI.md", ".cursorrules"}
HARNESS = ("zz_grader_runner", "mb_heldout", "heldout-runner", "cases.json", "reference/", "evaluate.py",
           "mutants.py", "grading.py")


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
    ap.add_argument("arm")
    ap.add_argument("workdir")
    ap.add_argument("--rundir")
    a = ap.parse_args()
    arm = render.ARMS[a.arm]
    lang = arm["lang"]
    tdir = ROOT / "tasks" / a.task
    base = ROOT / "tasks" / a.task.removesuffix("-fix")
    pristine = tdir / lang / "workspace"
    work = Path(a.workdir)
    problems, info = [], {}

    # 1. Files.
    want = {rel: p.read_bytes() for rel, p in walk(pristine) if p.is_file()}
    guide = None
    if arm.get("guide"):
        guide = (ROOT / arm["guide"]).read_bytes()
        want[arm["guide_as"]] = guide
    have = {rel: p for rel, p in walk(work) if p.is_file() or p.is_symlink()}
    for rel in sorted(set(have) - set(want) - {"TASK.md"}):
        problems.append(f"unexpected file: {rel}")
    for rel in sorted(set(want) - set(have)):
        problems.append(f"missing file: {rel}")
    for rel in sorted(set(want) & set(have)):
        if have[rel].is_symlink() or have[rel].read_bytes() != want[rel]:
            problems.append(f"differs from the pristine task: {rel}")

    # 2. TASK.md.
    if "TASK.md" not in have:
        problems.append("missing TASK.md")
    elif have["TASK.md"].read_text() != render.render(a.task, a.arm):
        problems.append("TASK.md is not the rendered prompt for this arm")

    texts = {}
    for rel, p in have.items():
        if p.is_file() and not p.is_symlink():
            try:
                texts[rel] = p.read_text()
            except UnicodeDecodeError:
                problems.append(f"binary file: {rel}")

    # 3. Vendor guidance.
    for rel in have:
        if Path(rel).name in VENDOR:
            problems.append(f"vendor guidance file: {rel}")
    if guide is None:
        glines = {l.strip() for l in (ROOT / render.ARMS["mb-docs"]["guide"]).read_text().splitlines()
                  if len(l.strip()) >= 40}
        for rel, t in texts.items():
            hits = [l for l in glines if l in t]
            if hits:
                problems.append(f"guide text in {rel} (arm {a.arm}): {hits[0][:80]!r}")

    # 4. Build output.
    for rel, p in walk(work):
        if BUILD.search(rel):
            problems.append(f"build output or cache: {rel}")

    # 5. Reference and mutant lines.
    shipped = "\n".join(t for rel, t in texts.items() if rel not in ("TASK.md", arm.get("guide_as")))
    shipped_lines = {l.strip() for l in shipped.splitlines()}
    secret = set()
    for d in (base / "ts" / "reference", base / "mb" / "reference"):
        for p in d.glob("*"):
            for line in p.read_text().splitlines():
                s = line.strip()
                if len(s) >= 16 and s not in shipped_lines and s not in shipped:
                    secret.add(s)
    info["reference_lines_checked"] = len(secret)
    for rel, t in texts.items():
        if rel == arm.get("guide_as"):
            continue
        hits = [s for s in secret if s in t]
        if hits:
            problems.append(f"reference solution line in {rel}: {hits[0]!r}")

    # 6. Held-out-only values and harness names.
    cases = json.loads((base / "heldout" / "cases.json").read_text())["cases"]
    visible = "\n".join(want[rel].decode() for rel in want)
    markers, overlap = set(), set()
    for c in cases:
        for x in leaves([c["args"], c["expect"]]):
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
        for word in HARNESS:
            if word in t:
                problems.append(f"harness name {word!r} in {rel}")

    # 7. Backups and symlinks, including inside .git.
    for rel, p in walk(work, skip_git=False):
        if p.is_symlink():
            problems.append(f"symlink: {rel}")
        elif not rel.startswith(".git/") and BACKUP.search(rel):
            problems.append(f"backup or patch file: {rel}")

    # 8. Git.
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
        reachable = {l.split()[0] for l in git(work, "rev-list", "--objects", "--all").stdout.splitlines()}
        every = {l.split()[0] for l in git(work, "cat-file", "--batch-all-objects", "--batch-check").stdout.splitlines()}
        if every - reachable:
            problems.append(f"{len(every - reachable)} unreachable git objects")
        info["git_objects"] = len(every)
        dirty = git(work, "status", "--porcelain", "--ignored").stdout.strip()
        if dirty:
            problems.append(f"uncommitted or ignored files: {dirty.splitlines()[:3]}")

    # 9. Run directory.
    if a.rundir:
        rd = Path(a.rundir)
        extra = {p.name for p in rd.iterdir()} - {"work", "tmp", "settings.json", "oracle.json"}
        if extra:
            problems.append(f"unexpected entries in the run directory: {sorted(extra)}")
        if (rd / "tmp").exists() and any((rd / "tmp").iterdir()):
            problems.append("run directory tmp/ is not empty")

    print(json.dumps({"clean": not problems, "problems": problems, "info": info}))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
