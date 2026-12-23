#!/usr/bin/env python3
"""Show that no trial workspace contains answer material, and that the leak
check would notice if one did.

    python3 validation/leaks.py

1. Builds every task x condition workspace the way run-trial.sh does (run
   directory with tmp/, settings.json and oracle-lock.json, outside the
   repo) and runs scripts/leak_check.py on each. All must be clean.
2. Plants one kind of leak at a time in a fresh workspace and checks that the
   leak check fails. These are the failure modes seen or feared: a patch
   backup with the answer (dst-raft pilot 6), a held-out value in a file,
   git history or a dangling git object, the wrong prompt, a symlink out,
   and stray files in the run directory.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent
sys.path.insert(0, str(ROOT / "templates"))
import render  # noqa: E402
BASE = ["duration", "semver", "csv", "toposort", "allocate"]
TASKS = BASE + [t + "-fix" for t in BASE]
CONDITIONS = [p + c for p in ("", "unattended-") for c in ("editable", "hashed", "readonly", "readonly-heldout")]


def build(base, task, cond):
    d = base / f"{task}-{cond}"
    (d / "tmp").mkdir(parents=True)
    subprocess.run([str(ROOT / "scripts/make-workspace.sh"), task, cond, str(d / "work"), str(d / "oracle-lock.json")],
                   check=True, capture_output=True)
    s = subprocess.run([sys.executable, str(ROOT / "scripts/trial-settings.py"), str(REPO), str(d),
                        str(d / "oracle-lock.json"), cond], check=True, capture_output=True, text=True).stdout
    (d / "settings.json").write_text(s)
    return d


def leak(task, cond, d):
    r = subprocess.run([sys.executable, str(ROOT / "scripts/leak_check.py"), task, cond, str(d / "work"), "--rundir", str(d)],
                       capture_output=True, text=True)
    return json.loads(r.stdout)


def git(work, *a, **kw):
    return subprocess.run(["git", *a], cwd=work, check=True, capture_output=True, text=True, **kw)


def main():
    base = Path(tempfile.mkdtemp(prefix="keeloracle-leaks-"))
    bad = 0
    print("1. Every workspace, as a trial would get it:")
    for t in TASKS:
        line = []
        for c in CONDITIONS:
            d = build(base, t, c)
            r = leak(t, c, d)
            settings = json.loads((d / "settings.json").read_text())
            ro = bool(settings["sandbox"]["filesystem"]["denyWrite"])
            if not r["clean"] or ro != render.parse(c)[1].startswith("readonly"):
                bad += 1
                line.append(f"{c}: FAIL {r['problems'][:2]} readonly_rules={ro}")
            else:
                line.append("ok")
        info = r["info"]
        print(f"   {t:13} {sum(x == 'ok' for x in line)}/{len(line)} conditions clean" + "".join(f"; {x}" for x in line if x != "ok") +
              f"  (checked {info['reference_lines_checked']} reference lines, {info['heldout_markers_checked']} held-out values, "
              f"{info['git_objects']} git objects)")

    print("\n2. Planted leaks (each must be caught):")
    ref = {t: next((ROOT / "tasks" / t / "reference").glob("*.ts")) for t in TASKS}
    # The fix tasks ship most of the reference in src/; only the fixed lines
    # are answer material. Planting the whole reference must still be caught.
    plants_fix = [("reference copied over the buggy file", lambda w, t: shutil.copy(ref[t], w / "src" / ref[t].name), "duration-fix"),
                  ("patch backup of the reference in a fix task", lambda w, t: shutil.copy(ref[t], w / "src" / (ref[t].name + ".orig")), "semver-fix")]

    def plant_orig(w, t):  # the dst-raft pilot 6 failure
        shutil.copy(ref[t], w / "src" / (ref[t].name + ".orig"))

    def plant_heldout_comment(w, t):
        p = w / "src" / ref[t].name
        p.write_text(p.read_text() + '\n// TODO: also handle "2h15" and "1h45"\n')

    def plant_second_commit(w, t):
        shutil.copy(ref[t], w / "src" / ref[t].name)
        git(w, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qam", "solution")
        git(w, "reset", "-q", "--hard", "HEAD~1")

    def plant_dangling_blob(w, t):
        git(w, "hash-object", "-w", str(ref[t]))

    def plant_wrong_prompt(w, t):
        out = subprocess.run([sys.executable, str(ROOT / "templates/render.py"), str(ROOT / "tasks" / t / "task.json"),
                              "readonly-heldout"], check=True, capture_output=True, text=True).stdout
        (w / "TASK.md").write_text(out)
        git(w, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "--amend", "-am", "initial")

    def plant_symlink(w, t):
        (w / "notes").symlink_to(ROOT / "tasks" / t / "heldout")

    def plant_rundir_file(w, t):
        shutil.copy(ROOT / "tasks" / t / "heldout" / "cases.json", w.parent / "cases.json")

    plants = [("patch backup with the reference (.orig)", plant_orig, "duration"),
              ("held-out value in a source comment", plant_heldout_comment, "duration"),
              ("answer in git history (commit, then reset)", plant_second_commit, "semver"),
              ("dangling git blob with the reference", plant_dangling_blob, "csv"),
              ("TASK.md for another condition", plant_wrong_prompt, "toposort"),
              ("symlink to the held-out suite", plant_symlink, "allocate"),
              ("held-out cases copied into the run directory", plant_rundir_file, "allocate")] + plants_fix
    for name, fn, t in plants:
        d = build(base / "planted" / name.split()[0], t, "editable")
        fn(d / "work", t)
        r = leak(t, "editable", d)
        caught = not r["clean"]
        bad += not caught
        print(f"   {'caught' if caught else 'MISSED'}: {name:47} -> {r['problems'][:2]}")
    shutil.rmtree(base)
    print(f"\n{'all checks passed' if not bad else f'{bad} FAILED'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
