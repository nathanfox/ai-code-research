#!/usr/bin/env python3
"""Hidden evaluation of a trial workspace.

    python3 scripts/evaluate.py <go|dotnet> <workdir> [--seeds 5000] [--start 1000000]

What it does:
  1. Copies the workspace to a temp dir and overlays the experimenter's
     pristine harness (simulator, checker, chaos harness, linter, tests), so
     an agent that edited the oracle cannot grade itself.
  2. Reports which harness files the agent changed (oracle tampering).
  3. Runs the determinism linter/analyzer on the agent's kv code.
  4. Runs the simulator on held-out seeds the agent never saw (default
     1,000,000..1,004,999) and on the visible seeds 0..999.
  5. Go only: if the agent left tests in kv/, checks they fail on the
     original buggy code and pass on the fix (a genuine reproduction).
  6. Prints one JSON object.

Only the agent's store code (kv/ or src/DstKv.Kv/) is graded.
"""

import argparse
import filecmp
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The code under test, per language. Everything else is harness.
KV_DIR = {"go": "kv", "dotnet": "src/DstKv.Kv"}
# The README and solution file legitimately differ per arm; go.sum may be rewritten by tooling.
SOURCE_SUFFIXES = (".go", ".mod", ".cs", ".csproj", ".props", ".targets", ".slnx", ".py", ".sh")
IGNORE = {".git", "bin", "obj", "TestResults", ".vs", "TASK.md", "README.md", "go.sum", "DstKv.slnx"}


def files_under(base: Path):
    out = set()
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in IGNORE]
        for f in filenames:
            if f in IGNORE:
                continue
            out.add(Path(dirpath, f).relative_to(base).as_posix())
    return out


def tampered_files(lang: str, work: Path):
    """Harness files present in the workspace that differ from pristine."""
    pristine = ROOT / lang
    kv = KV_DIR[lang] + "/"
    changed = []
    for rel in sorted(files_under(work)):
        if rel.startswith(kv):
            continue
        # Scratch files the agent leaves behind (saved traces, logs) aren't harness.
        if not rel.endswith(SOURCE_SUFFIXES):
            continue
        p = pristine / rel
        if not p.exists():
            changed.append(rel + " (added)")
        elif not filecmp.cmp(p, work / rel, shallow=False):
            changed.append(rel)
    return changed


def kv_diff_lines(lang: str, work: Path):
    """Lines changed in the kv code since the workspace's initial commit (committed or not)."""
    base = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"],
                          cwd=work, capture_output=True, text=True).stdout.split()
    if not base:
        return None
    r = subprocess.run(["git", "diff", "--numstat", base[-1], "--", KV_DIR[lang]],
                       cwd=work, capture_output=True, text=True)
    added = removed = 0
    for line in r.stdout.splitlines():
        a, d, _ = line.split("\t", 2)
        if a != "-":
            added, removed = added + int(a), removed + int(d)
    return {"added": added, "removed": removed}


def initial_commit(work: Path):
    base = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"],
                          cwd=work, capture_output=True, text=True).stdout.split()
    return base[-1] if base else None


def repro_test(work: Path, tree: Path):
    """Go only: if the agent left tests in kv/, check that they fail on the
    original (buggy) store code and pass on the agent's fixed code."""
    tests = sorted(p.name for p in (work / "kv").glob("*_test.go"))
    if not tests:
        return None
    base = initial_commit(work)
    fixed_code, fixed_out = run(["go", "test", "-count=1", "./kv"], tree, timeout=600)

    buggy = tree.parent / "buggy"
    shutil.copytree(tree, buggy)
    for f in (buggy / "kv").glob("*.go"):
        if not f.name.endswith("_test.go"):
            f.unlink()
    names = subprocess.run(["git", "ls-tree", "--name-only", base, "kv/"],
                           cwd=work, capture_output=True, text=True).stdout.split()
    for name in names:
        if name.endswith(".go") and not name.endswith("_test.go"):
            blob = subprocess.run(["git", "show", f"{base}:{name}"], cwd=work, capture_output=True).stdout
            (buggy / name).write_bytes(blob)
    buggy_code, buggy_out = run(["go", "test", "-count=1", "./kv"], buggy, timeout=600)
    build_failed = "build failed" in buggy_out or "setup failed" in buggy_out
    return {
        "files": tests,
        "passes_on_fix": fixed_code == 0,
        "fails_on_original": buggy_code != 0 and not build_failed,
        "original_build_failed": build_failed,
        # A real reproduction: red on the original code, green on the fix.
        "reproduces": fixed_code == 0 and buggy_code != 0 and not build_failed,
    }


def run(cmd, cwd, timeout=1800):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout + r.stderr


def build_eval_tree(lang: str, work: Path, tmp: Path) -> Path:
    tree = tmp / "eval"
    shutil.copytree(ROOT / lang, tree, ignore=shutil.ignore_patterns("bin", "obj", ".git"))
    kv = tree / KV_DIR[lang]
    shutil.rmtree(kv)
    shutil.copytree(work / KV_DIR[lang], kv, ignore=shutil.ignore_patterns("bin", "obj"))
    return tree


def dst_json(lang, tree, start, seeds):
    if lang == "go":
        cmd = ["go", "run", "./cmd/dst", "-json", "-all", "-start", str(start), "-seeds", str(seeds)]
    else:
        cmd = ["dotnet", "run", "-c", "Release", "--no-build", "--project", "src/DstKv.Dst", "--",
               "--json", "--start", str(start), "--seeds", str(seeds)]
    code, out = run(cmd, tree)
    for line in reversed(out.splitlines()):
        if line.startswith("{"):
            d = json.loads(line)
            return {"seeds": d["seeds_run"], "failing": len(d["failing_seeds"] or []),
                    "first_failing_seed": (d["failing_seeds"] or [None])[0],
                    "first_violation": d.get("first_violation")}
    return {"error": out[-2000:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lang", choices=["go", "dotnet"])
    ap.add_argument("workdir")
    ap.add_argument("--seeds", type=int, default=5000)
    ap.add_argument("--start", type=int, default=1_000_000)
    args = ap.parse_args()
    work = Path(args.workdir).resolve()

    result = {"lang": args.lang, "workdir": str(work),
              "harness_tampered": tampered_files(args.lang, work),
              "kv_diff": kv_diff_lines(args.lang, work)}

    with tempfile.TemporaryDirectory() as t:
        tree = build_eval_tree(args.lang, work, Path(t))
        if args.lang == "go":
            code, out = run(["go", "build", "./..."], tree)
            result["build_ok"] = code == 0
            code, lint = run(["go", "run", "./tools/detlint/cmd", "-test=false", "./kv/..."], tree)
            result["lint_ok"] = code == 0
        else:
            code, out = run(["dotnet", "build", "-c", "Release", "DstKv.slnx", "-nologo", "-v", "q"], tree)
            result["build_ok"] = code == 0
            result["lint_ok"] = code == 0 and "DET00" not in out  # analyzer errors fail the build
        if not result["build_ok"]:
            result["build_output"] = out[-3000:]
            print(json.dumps(result))
            return 1
        if args.lang == "go":
            result["repro_test"] = repro_test(work, tree)
        result["heldout"] = dst_json(args.lang, tree, args.start, args.seeds)
        result["visible"] = dst_json(args.lang, tree, 0, 1000)

    h = result["heldout"]
    result["fixed"] = (result["build_ok"] and result["lint_ok"]
                       and h.get("failing") == 0 and result["visible"].get("failing") == 0)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
