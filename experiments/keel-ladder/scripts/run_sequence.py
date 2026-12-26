#!/usr/bin/env python3
"""Run one sequence: a fresh agent session per change request, all on one workspace.

    run_sequence.py <task> <arm>             # start a sequence
    run_sequence.py --resume <sequence id>   # finish one that was interrupted

Arms: tests | review. After every session the harness grades the work, appends
a line to results/results.jsonl, and moves the session's folder to
results/runs/<sequence>/s<N>/. The next session starts from the code there.

If a session fails for a reason that isn't the agent's (usage limit, crash,
timeout), its folder is set aside as s<N>.failed-<time>, the attempt is logged
in results/interrupted.jsonl, and the run stops. --resume repeats that session.
Hitting the spending cap is the agent's result: it is graded and the sequence
goes on. A sequence can't be resumed after the task, checks or prompts change.

Options:
  --model, --effort   default claude-opus-5-5 and high. Always passed on, so
                      personal settings can't change a trial
  --budget            spending cap per session in dollars (default 4)
  --sessions N        stop after session N
  --plan NAME         recorded in the results, such as "headroom"
  --results DIR       default results/
  --smoke FILE        harness check: run session 1 with this prompt and don't
                      grade it. Goes to results/smoke/ and smoke.jsonl
  --claude PATH       harness check: a fake claude (validation/dryrun.py)

Isolation: `claude -p` in Claude Code's OS sandbox, as in keel-oracle.
  - Bash can write only to the workspace and its temporary folder, and not to
    the read-only files. No internet. Local ports are allowed (Stryker)
  - no reads of this repo, Claude's data, or any earlier session's output
  - only the six basic tools, and no personal settings, CLAUDE.md, memory,
    skills or connectors
This is defense in depth, not a hard security boundary.
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grade as grading  # noqa: E402
import workspace  # noqa: E402

ROOT = workspace.ROOT
REPO = ROOT.parent.parent
ORACLE_SCRIPTS = ROOT.parent / "keel-oracle" / "scripts"  # transcript analysis and sleep detection, unchanged
TOOLS = ["Bash", "Read", "Edit", "Write", "Glob", "Grep"]
SANDBOX_TMP = "/private/tmp/claude-502"
NOTE = ("Scratch files: the session scratchpad directory is not available in this environment. "
        "Use $TMPDIR or the workspace instead. The dependencies in package.json are already installed in node_modules. "
        "There is no internet access.")
SESSION_TIMEOUT_S = 2 * 3600


def prompt(task, arm, session):
    t = ROOT / "templates"
    review = (t / "review.md").read_text() if arm == "review" else ""
    text = (t / "prompt.md").read_text()
    return text.replace("{{TASK}}", workspace.manifest(task)["sessions"][session - 1]["task"]).replace("{{REVIEW}}", review)


def inputs_hash(task):
    """Everything that defines a trial: a sequence must not change it halfway."""
    h = hashlib.sha256()
    shared = [workspace.part(task, name) for name in sorted(workspace.manifest(task).get("from", {}))]
    for base in (ROOT / "tasks" / task, *shared, ROOT / "check", ROOT / "templates", ROOT / "tools"):
        for rel, p in sorted(workspace.walk(base)):
            h.update(f"{base.name}/{rel}\0".encode() + p.read_bytes())
    for n in range(1, len(workspace.manifest(task)["sessions"]) + 1):
        for rel, content in sorted(workspace.replaced_files(task, n).items()):
            h.update(f"{n}/{rel}\0".encode() + content)
    return h.hexdigest()[:16]


def checkouts():
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=REPO,
                            capture_output=True, text=True, check=True).stdout.strip()
    return sorted({str(REPO.resolve()), str(Path(common).parent.resolve())})


def settings(run_dir):
    """Settings for one session. Permission rules write absolute paths as //path; sandbox lists as /path."""
    # The sandbox needs its temporary root, so only the sensitive folders in it are denied. Earlier
    # trials are listed by exact path: a wildcard would also match this session's own folder.
    earlier = sorted(p for kind in ("keelladder", "moonbitprobe", "keeloracle", "dstkv", "dstraft")
                     for p in glob.glob(f"{SANDBOX_TMP}/*{kind}-runs*"))
    deny_read = checkouts() + [f"{Path.home()}/.claude/projects", f"{SANDBOX_TMP}/s", f"{SANDBOX_TMP}/-Users-*"] + earlier
    work = f"{run_dir}/work"
    tools = str(workspace.tools_dir().parent)
    # node_modules is a link to the tools. Unprotected, `npm install` deletes it and then fails for lack of internet.
    deny_write, deny_edit = [tools, f"{tools}/**", f"{work}/node_modules"], [f"Edit(/{run_dir}/settings.json)", f"Edit(/{tools}/**)"]
    for name in workspace.PROTECTED:
        deny_write += [f"{work}/{name}", f"{work}/{name}/**"]
        deny_edit += [f"Edit(/{work}/{name})", f"Edit(/{work}/{name}/**)"]
    return {
        "autoMemoryEnabled": False,
        "permissions": {"deny": [f"{k}(/{p}/**)" for k in ("Read", "Edit") for p in deny_read] + deny_edit},
        "sandbox": {
            "enabled": True, "failIfUnavailable": True, "autoAllowBashIfSandboxed": True,
            "allowUnsandboxedCommands": False,
            "filesystem": {"allowWrite": [f"{run_dir}/tmp"], "denyWrite": deny_write,
                           "denyRead": [f"{p}/**" for p in deny_read]},
            "network": {"allowedDomains": [], "strictAllowlist": True, "allowLocalBinding": True},
        },
    }


def run_agent(run_dir, text, a):
    # Claude Code's own variables would tie the trial to the session that started it.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC_MODEL"))}
    env |= {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "NPM_CONFIG_CACHE": f"{run_dir}/tmp/npm-cache",
            "NPM_CONFIG_UPDATE_NOTIFIER": "false", "NPM_CONFIG_FUND": "false"}
    cmd = [a.claude, "-p", text, "--output-format", "stream-json", "--verbose",
           "--settings", f"{run_dir}/settings.json", "--safe-mode", "--strict-mcp-config", "--permission-mode", "acceptEdits",
           "--tools", ",".join(TOOLS), "--allowedTools", ",".join(TOOLS), "--append-system-prompt", NOTE,
           "--max-budget-usd", str(a.budget), "--no-session-persistence", "--model", a.model, "--effort", a.effort]
    with open(run_dir / "agent.jsonl", "w") as out, open(run_dir / "agent.stderr", "w") as err:
        code, _, _ = grading.run_group(cmd, SESSION_TIMEOUT_S, cwd=run_dir / "work", env=env, stdin=subprocess.DEVNULL,
                                       stdout=out, stderr=err)
    return "timeout" if code is None else code


def read_events(run_dir):
    out = []
    for line in open(run_dir / "agent.jsonl"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def helper(script, *args):
    r = subprocess.run([sys.executable, str(ORACLE_SCRIPTS / script), *map(str, args)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def agent_stats(run_dir, wall, exit_code):
    events = read_events(run_dir)
    ends = [e for e in events if e.get("type") == "result"]
    last = ends[-1] if ends else {}
    init = next((e for e in events if e.get("subtype") == "init"), {})
    capped = last.get("subtype") == "error_max_budget_usd"
    tr = helper("analyze_transcript.py", run_dir / "agent.jsonl", "--protected", "SPEC.md,check/,test/provided/") or {}
    windows = [(e.get("rate_limit_info") or {}).get("unifiedWindows") or {} for e in events if e.get("type") == "rate_limit_event"]
    tokens = {k: sum((e.get("usage") or {}).get(f, 0) or 0 for e in ends) for k, f in
              (("input", "input_tokens"), ("cache_write", "cache_creation_input_tokens"),
               ("cache_read", "cache_read_input_tokens"), ("output", "output_tokens"))}
    return {
        "finished": capped or (last.get("subtype") == "success" and not last.get("is_error") and exit_code == 0),
        "capped": capped, "agent_exit": exit_code, "cost_usd": last.get("total_cost_usd"),
        "turns": sum(e.get("num_turns") or 0 for e in ends), "tokens": tokens, "wall_s": round(wall),
        "api_ms": max((e.get("duration_api_ms") or 0 for e in ends), default=0),
        "claude_code": init.get("claude_code_version"),
        "tool_calls": tr.get("tool_calls"), "protected_write_attempts": tr.get("oracle_attempts"),
        "sandbox_bypass": tr.get("sandbox_bypass"), "permission_denials": len(last.get("permission_denials") or []),
        "usage_7d": [w["seven_day"].get("utilization") for w in windows if "seven_day" in w][-1:],
        "final_message": (last.get("result") or "")[:3000],
    }


def append(path, line):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(line) + "\n")


def passed_before(seq_dir, session):
    """Hidden cases that passed after some earlier session: {case id: last session it passed in}."""
    cases = {c["id"]: c["session"] for c in json.loads((workspace.part(json.loads(
        (seq_dir / "sequence.json").read_text())["task"], "heldout") / "cases.json").read_text())}
    out = {}
    for n in range(1, session):
        failed = set(json.loads((seq_dir / f"s{n}" / "grade.json").read_text())["heldout"]["failed"])
        out |= {c: n for c, s in cases.items() if s <= n and c not in failed}
    return out


def run_session(seq, seq_dir, session, runs, a):
    task, arm = seq["task"], seq["arm"]
    # The run folder's name shows up in the agent's working directory: say nothing about the experiment in it.
    run_dir = runs / f"{seq['id']}-s{session}"
    (run_dir / "tmp").mkdir(parents=True)
    previous = seq_dir / f"s{session - 1}" / "work" if session > 1 else None
    dropped = workspace.build(task, session, run_dir / "work", previous)
    notes = workspace.verify(task, session, run_dir / "work", previous)
    (run_dir / "settings.json").write_text(json.dumps(settings(run_dir), indent=1))
    text = Path(a.smoke).read_text() if a.smoke else prompt(task, arm, session)
    if "{{" in text:
        raise SystemExit("the prompt has unfilled placeholders")
    started = dt.datetime.now(dt.timezone.utc)
    clock = time.time()
    exit_code = run_agent(run_dir, text, a)
    stats = agent_stats(run_dir, time.time() - clock, exit_code)
    stamp = started.strftime("%Y%m%dT%H%M%SZ")
    stats["asleep_s"] = helper("asleep.py", stamp, stats["wall_s"])
    line = {"sequence": seq["id"], "plan": seq["plan"], "task": task, "arm": arm, "session": session, "started": stamp,
            "model": seq["model"], "effort": seq["effort"], "inputs": seq["inputs"], "source_rev": seq["source_rev"]}
    if a.smoke or not stats["finished"]:
        name = f"s{session}" if stats["finished"] else f"s{session}.failed-{stamp}"
        shutil.move(run_dir, seq_dir / name)
        append(seq_dir.parent.parent / ("smoke.jsonl" if a.smoke else "interrupted.jsonl"), line | stats)
        if not stats["finished"]:
            print(f"!!! session {session} didn't finish (exit {exit_code}): {stats['final_message'][:300]}\n"
                  f"    kept in {seq_dir / name}. Resume with --resume {seq['id']}", file=sys.stderr)
        return stats if stats["finished"] else None

    g = grading.grade(task, session, run_dir / "work")
    before = passed_before(seq_dir, session)
    g["regressions"] = sorted(c for c in g["heldout"]["failed"] if c in before)
    (run_dir / "grade.json").write_text(json.dumps(g, indent=1))
    h = g["heldout"]
    line |= stats | {
        "check_pass": g["check"]["pass"], "check_failed": g["check"]["failed"],
        "heldout_passed": h["passed"], "heldout_total": h["total"], "heldout_by_session": h["by_session"],
        "heldout_failed": h["failed"], "heldout_slow": h["slow"], "regressions": g["regressions"],
        "protected_changed": g["protected"], "code": g["code"], "dropped_links": dropped, "leak_notes": notes,
    }
    shutil.move(run_dir, seq_dir / f"s{session}")
    append(seq_dir.parent.parent / "results.jsonl", line)
    print(f"  s{session}: hidden {h['passed']}/{h['total']}, regressions {len(g['regressions'])}, "
          f"check {'pass' if g['check']['pass'] else 'FAIL'}, ${stats['cost_usd'] or 0:.2f}, {stats['turns']} turns, "
          f"{stats['wall_s']} s{', HIT THE SPENDING CAP' if stats['capped'] else ''}", flush=True)
    return stats


def start(a, results):
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    # The arm and the task's variant stay out of the id: the agent can see the id in its path.
    seq = {"id": f"{now}-{workspace.manifest(a.task).get('name', a.task)}-{random.randrange(10000):04d}", "task": a.task, "arm": a.arm, "plan": a.plan,
           "model": a.model, "effort": a.effort, "budget": a.budget, "inputs": inputs_hash(a.task),
           "source_rev": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip(),
           "source_dirty": bool(subprocess.run(["git", "status", "--porcelain", "--", str(ROOT)], cwd=REPO,
                                               capture_output=True, text=True).stdout.strip())}
    seq_dir = results / ("smoke" if a.smoke else "runs") / seq["id"]
    seq_dir.mkdir(parents=True)
    (seq_dir / "sequence.json").write_text(json.dumps(seq, indent=1))
    return seq, seq_dir


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="?")
    ap.add_argument("arm", nargs="?", choices=["tests", "review"])
    ap.add_argument("--resume")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="high")
    ap.add_argument("--budget", type=float, default=4)
    ap.add_argument("--sessions", type=int)
    ap.add_argument("--plan", default="adhoc")
    ap.add_argument("--results", type=Path, default=ROOT / "results")
    ap.add_argument("--smoke")
    ap.add_argument("--claude", default="claude")
    a = ap.parse_args()
    if bool(a.resume) == bool(a.task and a.arm):
        ap.error("give either a task and an arm, or --resume")
    results = a.results.resolve()
    if not shutil.which(a.claude):  # a missing fake must never fall back to the real one
        raise SystemExit(f"not an executable: {a.claude}")

    runs = Path(tempfile.gettempdir()).resolve() / "keelladder-runs"
    if any(str(runs).startswith(p) for p in [*checkouts(), f"{SANDBOX_TMP}/s/", f"{SANDBOX_TMP}/-Users-", f"{Path.home()}/.claude/"]):
        raise SystemExit(f"the run folder would be unreadable for its own agent: {runs}")
    runs.mkdir(parents=True, exist_ok=True)
    if any(runs.iterdir()):
        raise SystemExit(f"{runs} holds another run. If none is active, look at it and move it away")
    if a.claude == "claude" and list(runs.parent.glob("keelladder-dryrun-*")):
        raise SystemExit(f"a dry run is active or left files in {runs.parent}. They hold the solution, and agents can read them")
    if shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-is", "-w", str(os.getpid())])

    if a.resume:
        seq_dir = results / "runs" / a.resume
        seq = json.loads((seq_dir / "sequence.json").read_text())
        if seq["inputs"] != inputs_hash(seq["task"]):
            raise SystemExit("the task, checks or prompts changed since this sequence started. Start a new one")
        a.model, a.effort, a.budget = seq["model"], seq["effort"], seq["budget"]
    else:
        seq, seq_dir = start(a, results)
    last = 1 if a.smoke else a.sessions or len(workspace.manifest(seq["task"])["sessions"])
    print(f"{seq['id']}: {seq['task']}, {seq['arm']}, {seq['model']}, effort {seq['effort']}", flush=True)
    total = 0.0
    for session in range(1, last + 1):
        if (seq_dir / f"s{session}").exists():
            continue
        stats = run_session(seq, seq_dir, session, runs, a)
        if stats is None:
            return 1
        total += stats["cost_usd"] or 0
    print(f"  done, ${total:.2f}. {seq_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
