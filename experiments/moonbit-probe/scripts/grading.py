"""Shared grading code for both languages. Grader-side only.

Used by evaluate.py (one trial), tasks/mutants.py (fixture validation) and
validation/selftest.py. A "tree" is a scratch copy of a task's pristine
workspace with some code put in: the agent's, a reference, or a mutant.

  ts_tree / mb_tree        build a tree
  visible(lang, ...)       run the pristine visible suite, per test
  heldout(lang, ...)       run the held-out cases; raw outputs per case id
  score(results, cases)    compare raw outputs with the spec's answers
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TASKS = ROOT / "tasks"
MOON_HOME = os.environ.get("MOON_HOME", str(Path.home() / ".moon"))
MB_ENV = dict(os.environ, MOON_HOME=MOON_HOME, PATH=f"{MOON_HOME}/bin:" + os.environ.get("PATH", ""))
TIMEOUT_S = 300

import mb_heldout  # noqa: E402  (same directory)

# Files the grader always takes from the pristine task, whatever the agent did.
MB_ORACLE = ("SPEC.md", "moon.mod")
SKIP_DIRS = {".git", "_build", ".mooncakes", "target", "node_modules", ".moonagent"}


def base_task(task):
    """'duration-fix' -> 'duration': fix variants share their base task's grading."""
    return task.removesuffix("-fix")


def meta(task):
    return json.loads((TASKS / task / "task.json").read_text())


def cases(task):
    return json.loads((TASKS / base_task(task) / "heldout" / "cases.json").read_text())["cases"]


def run(cmd, cwd, env=None, timeout=TIMEOUT_S):
    try:
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        return None, out, "timeout"


def copy_agent(src: Path, dest: Path, skip=()):
    """Copy an agent workspace's files (no VCS, build output or symlinks)."""
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if rel.parts[0] in SKIP_DIRS or p.is_symlink() or not p.is_file() or rel.as_posix() in skip:
            continue
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest / rel)


# ---------------------------------------------------------------- TypeScript

def ts_tree(task, dest: Path, agent: Path = None, files: dict = None):
    """Pristine TS workspace with src/ replaced by the agent's src/ or by `files` (name -> text)."""
    shutil.copytree(TASKS / task / "ts" / "workspace", dest)
    shutil.rmtree(dest / "src")
    (dest / "src").mkdir()
    if agent is not None and (agent / "src").is_dir():
        copy_agent(agent / "src", dest / "src")
    for name, text in (files or {}).items():
        (dest / "src" / name).write_text(text)
    return dest


def ts_visible(tree: Path, test_glob="test/**/*.test.ts"):
    code, out, err = run(["node", "--test", f"--test-reporter={HERE / 'test-reporter.mjs'}",
                          "--test-timeout=20000", test_glob], tree)
    tests = []
    for line in out.splitlines():
        if line.startswith("{"):
            try:
                tests.append(json.loads(line))
            except ValueError:
                pass
    return {"exit": code, "passed": sorted(t["name"] for t in tests if t["pass"] and not t["skip"] and not t["todo"]),
            "failed": sorted(t["name"] for t in tests if not t["pass"]), "total": len(tests),
            **({"error": (err or out)[-1500:]} if not tests else {})}


def ts_heldout(task, tree: Path):
    """Raw outputs per case id, restarting after a case that hangs or kills the process (as for MoonBit)."""
    m = meta(task)["ts"]
    cases_path = TASKS / base_task(task) / "heldout" / "cases.json"
    cs = cases(task)
    results, start, restarts = {}, 0, 0
    while start < len(cs):
        code, out, err = run(["node", str(HERE / "heldout-runner.ts"), str(tree / m["module"]), m["export"],
                              ",".join(m["errors"]), str(cases_path), str(start)], tree, timeout=mb_heldout.CASE_TIMEOUT_S)
        last, done = start - 1, False
        for line in out.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if "load_error" in d:
                return {"error": d["load_error"][-1500:]}
            if d.get("done"):
                done = True
            elif "i" in d:
                k = d.pop("i")
                results[k] = d
                last = max(last, k)
        if done:
            break
        bad = last + 1
        if bad >= len(cs):
            break
        results[bad] = {"timeout": True} if code is None else {"panic": (err.strip().splitlines() or ["?"])[-1][:300]}
        start, restarts = bad + 1, restarts + 1
    return {"results": {c["id"]: results.get(k, {"missing": True}) for k, c in enumerate(cs)}, "restarts": restarts}


# ------------------------------------------------------------------ MoonBit

def is_mb_test_file(name):
    return bool(re.search(r"_(wb)?test\.mbt$", name)) or name.endswith(".mbt.md")


def mb_tree(task, dest: Path, agent: Path = None, files: dict = None, keep_agent_tests=False):
    """Pristine MoonBit workspace, plus the agent's files (or `files`, name -> text).

    The oracle (SPEC.md, moon.mod, the visible test file) always comes from the
    pristine task. Unless keep_agent_tests, the agent's other test files are
    left out: a broken one would stop the visible suite from compiling.
    """
    m = meta(task)["mb"]
    pristine = TASKS / task / "mb" / "workspace"
    shutil.copytree(pristine, dest)
    if agent is not None or files:
        # Only the oracle stays from the pristine task: a fix variant's buggy
        # code must not linger next to the agent's (renamed or split) files.
        for p in list(dest.rglob("*")):
            if p.is_file() and p.relative_to(dest).as_posix() not in set(MB_ORACLE) | {m["visible_tests"], ".gitignore"}:
                p.unlink()
    if agent is not None:
        skip = set(MB_ORACLE) | {m["visible_tests"]}
        copy_agent(agent, dest, skip=skip)
        if not keep_agent_tests:
            for p in list(dest.rglob("*")):
                if p.is_file() and is_mb_test_file(p.name) and p.relative_to(dest).as_posix() != m["visible_tests"]:
                    p.unlink()
    for name, text in (files or {}).items():
        (dest / name).write_text(text)
    if not (dest / "moon.pkg").exists():
        (dest / "moon.pkg").write_text("")
    return dest


VISIBLE_LINE = re.compile(r'^\[(?P<pkg>[^\]]+)\] test (?P<file>[^\s:]+):(?P<line>\d+) \("(?P<name>.*)"\) (?P<status>ok|failed)')


def mb_test_names(path: Path):
    return re.findall(r'(?m)^test "((?:[^"\\]|\\.)*)"', path.read_text())


def mb_visible(task, tree: Path, files_filter=None):
    """Run `moon test` in tree. Per-test results for the tests in files_filter (default: the visible file)."""
    m = meta(task)["mb"]
    want_files = files_filter or {m["visible_tests"]}
    code, out, err = run(["moon", "test", "--frozen", "-v", "--target", "wasm-gc"], tree, env=MB_ENV)
    passed, failed = [], []
    for line in out.splitlines():
        g = VISIBLE_LINE.match(line)
        if g and Path(g["file"]).name in want_files:
            (passed if g["status"] == "ok" else failed).append(g["name"])
    r = {"exit": code, "passed": sorted(passed), "failed": sorted(failed), "total": len(passed) + len(failed)}
    if code != 0 and not (passed or failed):
        r["error"] = "timeout" if code is None else (out + err)[-1500:]
        r["diagnostics"] = mb_heldout.diagnostics(tree)[:20]
    return r


def mb_heldout_run(task, tree: Path):
    return mb_heldout.heldout(base_task(task), tree)


# --------------------------------------------------------------- comparing

def matches(got, exp):
    if not isinstance(got, dict) or exp is None:
        return False
    if "value" in exp:
        return "value" in got and got.get("type") != "undefined" and got["value"] == exp["value"]
    if "throws" in exp:
        if got.get("throws") != exp["throws"]:
            return False
        return all((got.get("props") or {}).get(k) == v for k, v in (exp.get("props") or {}).items())
    return False


def score(raw, task):
    """raw: {"results": {id: outcome}} from either runner, or {"error": ...}."""
    cs = cases(task)
    if "results" not in raw:
        return {"error": raw.get("error"), "diagnostics": raw.get("diagnostics"), "pass": 0, "total": len(cs),
                "pass_rate": 0.0, "by_tag": {}}
    res = raw["results"]
    failed = [c for c in cs if not matches(res.get(c["id"]), c["expect"])]
    by_tag = {}
    for c in cs:
        for t in c["tags"] or ["untagged"]:
            b = by_tag.setdefault(t, [0, 0])
            b[1] += 1
            b[0] += matches(res.get(c["id"]), c["expect"])
    crashes = sum(1 for c in cs if any(k in (res.get(c["id"]) or {}) for k in ("panic", "timeout", "missing")))
    return {"pass": len(cs) - len(failed), "total": len(cs), "pass_rate": round((len(cs) - len(failed)) / len(cs), 4),
            "failed": [{"id": c["id"], "got": res.get(c["id"]), "expect": c["expect"]} for c in failed[:10]],
            "failed_ids": [c["id"] for c in failed],
            "by_tag": {t: {"pass": p, "total": n} for t, (p, n) in sorted(by_tag.items())},
            "crashes": crashes, "restarts": raw.get("restarts"),
            "stripped_inline_tests": raw.get("stripped_inline_tests")}


def visible(lang, task, tree):
    return ts_visible(tree) if lang == "ts" else mb_visible(task, tree)


def heldout(lang, task, tree):
    return ts_heldout(task, tree) if lang == "ts" else mb_heldout_run(task, tree)


def tree(lang, task, dest, agent=None, files=None, **kw):
    return (ts_tree if lang == "ts" else mb_tree)(task, dest, agent=agent, files=files, **kw)


def reference_files(lang, task):
    """name -> text of the reference solution (MoonBit: with its moon.pkg)."""
    d = TASKS / base_task(task) / lang / "reference"
    return {p.name: p.read_text() for p in sorted(d.iterdir()) if p.is_file()}
