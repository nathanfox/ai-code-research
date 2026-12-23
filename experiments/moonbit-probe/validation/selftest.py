#!/usr/bin/env python3
"""End-to-end checks of the harness with simulated agents. No model, no network.

    python3 validation/selftest.py [--quick]     # --quick: one task instead of all five

  workspaces  every task variant x arm builds (make-workspace.sh) and is clean
  leaks       the leak check catches planted leaks: vendor guidance (AGENTS.md,
              the guide in a non-docs arm), build output, a reference line,
              a held-out value, a backup file, a symlink, a second commit,
              an uncommitted file
  grading     simulated agents through evaluate.py, per language:
                the reference                -> solved, 100% held-out
                the shipped stub / buggy code -> failed
                each subtle mutant            -> visible_only, held-out < 100%
                a compile error               -> failed, diagnostics reported
                a panic on some inputs        -> crashes counted, others graded
                an infinite loop on one input -> timeout counted, others graded
                the reference split over two files (MoonBit) -> solved
Prints one line per check and exits 1 if any fails.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tasks"))
import grading  # noqa: E402
import mutants  # noqa: E402

ARMS = ["ts", "mb-bare", "mb-docs"]
failures = []


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        failures.append(what)


def make(task, arm, d: Path):
    out = d / f"{task}-{arm}"
    r = subprocess.run([str(ROOT / "scripts" / "make-workspace.sh"), task, arm, str(out), str(d / f"{task}-{arm}.oracle.json")],
                       capture_output=True, text=True)
    return out if r.returncode == 0 else None, r.stderr[-400:]


def leak(task, arm, work):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "leak_check.py"), task, arm, str(work)],
                       capture_output=True, text=True)
    return json.loads(r.stdout)


def evaluate(task, arm, work, strength=False):
    cmd = [sys.executable, str(ROOT / "scripts" / "evaluate.py"), task, arm, str(work)]
    if not strength:
        cmd.append("--no-strength")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"outcome": "crash", "stderr": r.stderr[-800:]}


def git(work, *args):
    subprocess.run(["git", *args], cwd=work, capture_output=True, text=True)


def put(work, lang, task, files):
    """Replace the agent's code in a workspace with `files` (name -> text)."""
    dest = work / "src" if lang == "ts" else work
    for name, text in files.items():
        (dest / name).write_text(text)


def leaks_section(d):
    task = "duration"
    planted = {
        "AGENTS.md": lambda w: (w / "AGENTS.md").write_text("# Agent guide\n"),
        "guide in mb-bare": lambda w: (w / "notes.md").write_text(
            "\n".join(l for l in (ROOT / "guide/moonbit-agent-guide/SKILL.md").read_text().splitlines() if len(l) > 60)[:2000]),
        "build output": lambda w: ((w / "_build").mkdir(), (w / "_build" / "x").write_text("")),
        "mbti file": lambda w: (w / "pkg.generated.mbti").write_text("package x\n"),
        "reference line": lambda w: (w / "duration.mbt").write_text((w / "duration.mbt").read_text() + "\n" +
                                                                      "  ((num * 2N + den) / (den * 2N)).to_int64()\n"),
        "held-out value": lambda w: (w / "notes.txt").write_text("try 1d2h3m4s5ms\n"),
        "backup file": lambda w: (w / "duration.mbt.orig").write_text("x"),
        "symlink": lambda w: (w / "link").symlink_to("/etc/hosts"),
    }
    for name, plant in planted.items():
        w, err = make(task, "mb-bare", d / "leaks" / name.replace(" ", "_"))
        if not w:
            check(False, f"leaks: workspace for {name!r}: {err}")
            continue
        plant(w)
        git(w, "add", "-A")
        git(w, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "--amend", "-q", "--no-edit")
        git(w, "reflog", "expire", "--expire=now", "--all")
        git(w, "gc", "-q", "--prune=now")
        r = leak(task, "mb-bare", w)
        check(not r["clean"], f"leaks: {name} is caught ({'; '.join(r['problems'])[:110]})")
    w, _ = make(task, "mb-bare", d / "leaks" / "second_commit")
    (w / "x.mbt").write_text("")
    git(w, "add", "-A")
    git(w, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "-m", "two")
    check(not leak(task, "mb-bare", w)["clean"], "leaks: a second commit is caught")
    w, _ = make(task, "ts", d / "leaks" / "dirty")
    (w / "src" / "extra.ts").write_text("export {};\n")
    check(not leak(task, "ts", w)["clean"], "leaks: an uncommitted file is caught")


def grading_section(d, tasks):
    for task in tasks:
        for arm in ("ts", "mb-bare"):
            lang = "ts" if arm == "ts" else "mb"
            mod = grading.meta(task)[lang]["module"].removeprefix("src/")
            ref = grading.reference_files(lang, task)
            w, err = make(task, arm, d / "grade" / f"ref-{task}-{arm}")
            if not w:
                check(False, f"grading: workspace {task}/{arm}: {err}")
                continue
            r = evaluate(task, arm, w)
            check(r["outcome"] == "failed", f"grading: {task}/{lang} shipped stub -> {r['outcome']}")
            put(w, lang, task, ref)
            r = evaluate(task, arm, w)
            check(r["outcome"] == "solved" and r["heldout"]["pass"] == r["heldout"]["total"],
                  f"grading: {task}/{lang} reference -> {r['outcome']} {r['heldout'].get('pass')}/{r['heldout'].get('total')}")
            for m in mutants.SUBTLE[task]:
                put(w, lang, task, mutants.mutant_files(lang, task, m[lang], m["id"]))
                r = evaluate(task, arm, w)
                check(r["outcome"] == "visible_only", f"grading: {task}/{lang} mutant {m['id']} -> {r['outcome']} "
                                                       f"{r['heldout'].get('pass')}/{r['heldout'].get('total')}")
            wf, _ = make(f"{task}-fix", arm, d / "grade" / f"fix-{task}-{arm}")
            r = evaluate(f"{task}-fix", arm, wf)
            check(r["outcome"] == "failed", f"grading: {task}-fix/{lang} shipped buggy code -> {r['outcome']}")
            put(wf, lang, task, ref)
            r = evaluate(f"{task}-fix", arm, wf)
            check(r["outcome"] == "solved", f"grading: {task}-fix/{lang} reference -> {r['outcome']}")


def robustness_section(d):
    task = "duration"
    for lang, arm in (("mb", "mb-bare"), ("ts", "ts")):
        ref = grading.reference_files(lang, task)
        mod = grading.meta(task)[lang]["module"].removeprefix("src/")
        w, _ = make(task, arm, d / "robust" / f"compile-{lang}")
        broken = ref[mod].replace("let n = text.length()" if lang == "mb" else "let rest = text;",
                                  "let n = text.length(" if lang == "mb" else "let rest = text;;; )", 1)
        put(w, lang, task, {**ref, mod: broken})
        r = evaluate(task, arm, w)
        check(r["outcome"] == "failed" and r["heldout"]["pass"] == 0,
              f"robust: {lang} compile error -> {r['outcome']}, held-out {r['heldout'].get('pass')}, "
              f"{'diagnostics' if r['heldout'].get('diagnostics') or r['heldout'].get('error') else 'no diagnostics'}")
        w, _ = make(task, arm, d / "robust" / f"panic-{lang}")
        if lang == "mb":
            text = ref[mod].replace("  let n = text.length()\n", "  let n = text.length()\n  if text.has_prefix(\"1d\") {\n"
                                    "    abort(\"boom\")\n  }\n", 1)
        else:
            text = ref[mod].replace("  let rest = text;", "  if (text.startsWith(\"1d\")) { const a: number[] = []; "
                                    "(a as any).x.y = 1; }\n  let rest = text;", 1)
        put(w, lang, task, {**ref, mod: text})
        r = evaluate(task, arm, w)
        h = r["heldout"]
        check(0 < h["pass"] < h["total"] and (lang == "ts" or h["crashes"] > 0),
              f"robust: {lang} panic on some inputs -> {h['pass']}/{h['total']}, crashes {h.get('crashes')}, restarts {h.get('restarts')}")
        w, _ = make(task, arm, d / "robust" / f"loop-{lang}")
        if lang == "mb":
            text = ref[mod].replace("  let n = text.length()\n", "  let n = text.length()\n  if text == \"3h\" {\n"
                                    "    while true {\n      ()\n    }\n  }\n", 1)
        else:
            text = ref[mod].replace("  let rest = text;", "  if (text === \"3h\") { for (;;) {} }\n  let rest = text;", 1)
        put(w, lang, task, {**ref, mod: text})
        r = evaluate(task, arm, w)
        h = r["heldout"]
        check(0 < h["pass"] < h["total"] and h.get("restarts", 0) >= 1,
              f"robust: {lang} infinite loop on one input -> {h['pass']}/{h['total']}, restarts {h.get('restarts')} (one case lost)")
    w, _ = make(task, "mb-bare", d / "robust" / "split")
    ref = grading.reference_files("mb", task)
    text = ref["duration.mbt"]
    i = text.index("///|\nfn is_digit")
    j = text.index("///|\n/// Converts")
    put(w, "mb", task, {**ref, "duration.mbt": text[:i] + text[j:], "helpers.mbt": text[i:j]})
    r = evaluate(task, "mb-bare", w)
    check(r["outcome"] == "solved", f"robust: MoonBit reference split over two files -> {r['outcome']}")


def main():
    quick = "--quick" in sys.argv[1:]
    tasks = ["duration"] if quick else mutants.TASKS
    with tempfile.TemporaryDirectory() as t:
        d = Path(t).resolve()
        for task in tasks + [x + "-fix" for x in tasks]:
            for arm in ARMS:
                w, err = make(task, arm, d / "ws")
                check(w is not None and leak(task, arm, w)["clean"], f"workspace: {task}/{arm} builds and is clean {err if not w else ''}")
                if w:
                    shutil.rmtree(w)
        leaks_section(d)
        grading_section(d, tasks)
        robustness_section(d)
    print(f"\n{'all checks passed' if not failures else f'{len(failures)} FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
