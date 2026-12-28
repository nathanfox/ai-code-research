#!/usr/bin/env python3
"""Run one attempt: a fresh agent, one ticket, one workspace. Grading is separate (grade.py).

    run_trial.py <bug> --model claude-haiku-5-5 --plan step1-haiku --approved
    run_trial.py <bug> --fake <program>      harness check: a scripted program in place of claude (check.py)

--approved is required because attempts cost money and Nathan approves them step by step.

The agent runs as `claude -p` on this machine, but every shell command it gives runs in a container (CLAUDE_CODE_SHELL_PREFIX):
  - no network, no credentials, no home folder, nothing but the workspace and its own packages, read-only system
  - Claude Code's OS sandbox surrounds the wrapper that starts those commands
  - its file tools can't read the home folder, this repository or other sessions' files
  - only the six basic tools, and no personal settings, CLAUDE.md, memory, skills or connectors

Caps: $5, and 60 minutes awake. What an agent leaves when it hits a cap is graded. An API or harness error is not:
it goes to results/interrupted.jsonl and the attempt has to be repeated.

results/runs/<id>/ gets the transcript, the prompt, source.patch (what counts) and other.patch (tests and anything else).
"""
import argparse
import contextlib
import datetime as dt
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from common import BUGS, CLAUDE, CONTAINER, REPO, ROOT, RUN, RUNS, SETTLE, SOCKET, TEMPLATES, WORK, docker, limits
import workspace

RESULTS = ROOT / "results"
TOOLS = "Bash,Read,Edit,Write,Glob,Grep"
NOTE = ("Bash commands run in a Linux container with 4 CPUs and no network. The other tools see the same workspace. "
        "Scratch files: the session scratchpad directory is not available in this environment. Use $TMPDIR in Bash, or the workspace.")
SKIP = {".git", "bin", "obj", "artifacts", "TestResults", ".vs"}
# $1 is a whole shell invocation that ends with: && pwd -P >| /tmp/claude-<uid>/cwd-<id>. Claude Code reads that file
# to follow `cd`, so it is copied out. The time limit stops commands whose client is gone.
# The wait matters: for one second after a file is replaced on the Mac, the container still sees the old one, so an agent
# could edit a file and build the old version. It also has to come before `cd`, or git sees the wrong owner.
WRAPPER = f'''#!/bin/bash
export DOCKER_HOST=unix://{SOCKET} DOCKER_CONFIG={RUN}/docker
/opt/homebrew/bin/docker exec -i -w / {CONTAINER} timeout -k 5 1800 bash -c "sleep {SETTLE}; cd $(printf %q "$PWD") && mkdir -p /tmp/claude-$UID; $1"; code=$?
cwd="${{1##*>| }}"
case "$cwd" in /tmp/claude-*/cwd-*) /opt/homebrew/bin/docker exec {CONTAINER} cat "$cwd" > "$cwd" 2>/dev/null ;; esac
exit $code
'''


def prompt(bug):
    lines = []
    for project, how in BUGS[bug]["tests"].items():
        run = "dotnet test" if how == "test" else "dotnet run"
        lines.append(f"  - `cd {project} && dotnet build --no-restore -f net10.0 && {run} --no-build -f net10.0`"
                     + (f" ({BUGS[bug]['notes'][project]})" if "notes" in BUGS[bug] else ""))
    text = (ROOT / "tickets" / "prompt.md").read_text()
    text = text.replace("{{TESTS}}", "\n".join(lines)).replace("{{TICKET}}", (ROOT / "tickets" / f"{bug}.md").read_text().strip())
    if "{{" in text:
        raise SystemExit("the prompt has unfilled placeholders")
    return text


def settings():
    home, tmp = os.path.expanduser("~"), f"/private/tmp/claude-{os.getuid()}"
    # Claude Code keeps this session's background output in tmp, so only the other sessions' folders are blocked.
    deny = [home, str(REPO), f"{tmp}/s", f"{tmp}/-Users-{os.path.basename(home)}*"]
    own = [RUN / n for n in ("wrap", "settings.json", "docker")]
    return {
        "autoMemoryEnabled": False,
        "permissions": {"deny": [f"{k}(/{p}/**)" for k in ("Read", "Edit") for p in deny] + [f"Edit(/{p})" for p in own]},
        "sandbox": {
            "enabled": True, "failIfUnavailable": True, "autoAllowBashIfSandboxed": True, "allowUnsandboxedCommands": False,
            "filesystem": {"denyRead": deny, "denyWrite": [str(p) for p in own]},
            "network": {"allowedDomains": [], "strictAllowlist": True, "allowLocalBinding": False, "allowUnixSockets": [str(SOCKET)]},
        },
    }


def refuse_if_busy():
    if RUN.exists() or docker("ps", "-aq", "--filter", f"name=^{CONTAINER}$").stdout.strip():
        raise SystemExit(f"{RUN} or the container '{CONTAINER}' exists: another attempt is running or was killed. Look at it first")


@contextlib.contextmanager
def environment(bug):
    """The workspace and its container. Both are gone afterwards."""
    refuse_if_busy()
    RUNS.mkdir(mode=0o700, exist_ok=True)
    try:
        workspace.extract(bug, WORK)
        (RUN / "docker").mkdir()
        (RUN / "wrap").write_text(WRAPPER)
        (RUN / "wrap").chmod(0o755)
        (RUN / "settings.json").write_text(json.dumps(settings(), indent=1))
        leaks = workspace.verify(bug)
        docker("run", "-d", "--name", CONTAINER, "--network", "none", *limits(), "-v", f"{WORK}:{WORK}",
               "-v", f"trial-pkgs-{bug}:/pkgs:ro", "-w", "/", "dst-sdk", "sleep", "infinity")
        yield leaks
    finally:
        docker("rm", "-f", CONTAINER, check=False)
        shutil.rmtree(RUN, ignore_errors=True)


def run_agent(claude, text, a, out, extra_env):
    # Claude Code's own variables would tie the attempt to the session that started it.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    env |= {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_SHELL_PREFIX": str(RUN / "wrap"), "CLAUDE_CODE_SHELL": "/bin/bash",
            "DISABLE_AUTOUPDATER": "1"} | extra_env
    cmd = [str(claude), "-p", text, "--output-format", "stream-json", "--verbose", "--settings", str(RUN / "settings.json"),
           "--safe-mode", "--strict-mcp-config", "--permission-mode", "acceptEdits", "--tools", TOOLS, "--allowedTools", TOOLS,
           "--append-system-prompt", NOTE, "--max-budget-usd", str(a.budget), "--no-session-persistence",
           "--model", a.model, "--effort", a.effort]
    with open(out / "agent.jsonl", "w") as o, open(out / "agent.stderr", "w") as e:
        p = subprocess.Popen(cmd, start_new_session=True, cwd=WORK, env=env, stdin=subprocess.DEVNULL, stdout=o, stderr=e)
        try:
            return p.wait(timeout=a.minutes * 60)  # this clock stops while the Mac sleeps
        except subprocess.TimeoutExpired:
            p.send_signal(signal.SIGINT)  # gives it the chance to report what it has cost
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.wait(timeout=20)
            return "timeout"
        finally:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()


def changes(bug):
    """{path: (before, after)} for every file the agent changed. It never runs git in the agent's repository,
    because the agent controls that repository's configuration."""
    before = {}
    with tarfile.open(TEMPLATES / f"{bug}.tar") as t:
        for m in t:
            rel = m.name.removeprefix("./")
            if m.isfile() and not SKIP & set(rel.split("/")):
                before[rel] = t.extractfile(m).read()
    after, links = {}, []
    for d, dirs, names in os.walk(WORK):
        dirs[:] = [x for x in dirs if x not in SKIP and not os.path.islink(os.path.join(d, x))]
        for n in names:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, WORK)
            if os.path.islink(p):
                links.append(rel)
            elif os.path.isfile(p):
                after[rel] = open(p, "rb").read()
    # Some tracked files sit in folders called bin or obj. Both sides skip those.
    return {r: (before.get(r), after.get(r)) for r in sorted(before.keys() | after.keys()) if before.get(r) != after.get(r)}, links


def counts(bug, rel):
    b = BUGS[bug]
    source = any(rel.startswith(p) for p in b["source"]) and not any(rel.startswith(p) for p in b.get("not_source", []))
    return source and (rel.endswith(".cs") or "/.PublicAPI/" in rel)


def write_patch(files, path, tmp):
    """A patch for `git apply`, made from two plain folders."""
    for side in (0, 1):
        for rel, pair in files.items():
            p = tmp / "ab"[side] / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if pair[side] is not None:
                p.write_bytes(pair[side])
    for side in "ab":
        (tmp / side).mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "diff", "--no-index", "--no-ext-diff", "--no-textconv",
                        "--no-color", "--no-prefix", "--binary", "a", "b"], cwd=tmp, capture_output=True, env=os.environ | {"GIT_CONFIG_GLOBAL": "/dev/null"})
    if r.returncode not in (0, 1):
        raise SystemExit(f"git diff: {r.stderr.decode()}")
    path.write_bytes(r.stdout)
    shutil.rmtree(tmp)


def stats(out, code):
    events = []
    for line in open(out / "agent.jsonl", errors="replace"):
        with contextlib.suppress(ValueError):
            e = json.loads(line)
            events += [e] if isinstance(e, dict) else []
    ends = [e for e in events if e.get("type") == "result"]
    last = ends[-1] if ends else {}
    init = next((e for e in events if e.get("subtype") == "init"), {})
    calls = [c for e in events if e.get("type") == "assistant" for c in e["message"]["content"] if c.get("type") == "tool_use"]
    capped = "cost" if last.get("subtype") == "error_max_budget_usd" else "time" if code == "timeout" else None
    # A session that ran out of time but never got an answer from the API has no result either.
    ok = bool(capped == "cost" or (capped == "time" and calls) or (code == 0 and last.get("subtype") == "success" and not last.get("is_error")))
    return {
        "finished": ok, "capped": capped, "agent_exit": code, "cost_usd": last.get("total_cost_usd"),
        "turns": sum(e.get("num_turns") or 0 for e in ends), "tool_calls": len(calls),
        "model_reported": init.get("model"), "tools": init.get("tools"), "connectors": init.get("mcp_servers"),
        "claude_code": init.get("claude_code_version"), "permission_denials": len(last.get("permission_denials") or []),
        "final_message": (last.get("result") or "")[:4000],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bug", choices=BUGS)
    ap.add_argument("--model", default="claude-opus-5-6")
    ap.add_argument("--effort", default="high")
    ap.add_argument("--budget", type=float, default=5)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--plan", default="adhoc")
    ap.add_argument("--approved", action="store_true")
    ap.add_argument("--fake")
    ap.add_argument("--fake-env", type=json.loads, default={}, help=argparse.SUPPRESS)
    ap.add_argument("--results", default=str(RESULTS), help=argparse.SUPPRESS)
    a = ap.parse_args()
    if bool(a.fake) == a.approved:
        raise SystemExit("Attempts need Nathan's approval: pass --approved once it is given, or --fake for a harness check")
    if a.approved and a.fake_env:
        raise SystemExit("--fake-env is for harness checks")
    claude = a.fake or CLAUDE
    if not os.access(claude, os.X_OK):
        raise SystemExit(f"not an executable: {claude}")
    for sig in (signal.SIGTERM, signal.SIGHUP):  # so that environment() cleans up
        signal.signal(sig, lambda *_: sys.exit(1))
    if shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-is", "-w", str(os.getpid())])

    refuse_if_busy()
    results = Path(a.results)
    started = dt.datetime.now(dt.timezone.utc)
    ident = f"{started:%Y%m%dT%H%M%SZ}-{a.bug}-{random.randrange(10000):04d}"
    out = results / "runs" / ident
    out.mkdir(parents=True)
    text = prompt(a.bug)
    (out / "prompt.md").write_text(text)
    line = {"id": ident, "bug": a.bug, "plan": a.plan, "model": a.model, "effort": a.effort, "budget": a.budget, "minutes": a.minutes,
            "started": f"{started:%Y-%m-%dT%H:%M:%SZ}"}
    with environment(a.bug) as leaks:
        clock, awake = time.time(), time.monotonic()
        code = run_agent(claude, text, a, out, a.fake_env)
        line |= {"wall_s": round(time.time() - clock), "awake_s": round(time.monotonic() - awake), "workspace": leaks}
        docker("rm", "-f", CONTAINER, check=False)  # nothing may change files any more
        changed, links = changes(a.bug)
        shutil.copy(RUN / "settings.json", out)
        source = {r: p for r, p in changed.items() if counts(a.bug, r)}
        other = {r: p for r, p in changed.items() if r not in source}
        write_patch(source, out / "source.patch", RUN / "diff")
        write_patch(other, out / "other.patch", RUN / "diff")
        line |= {"source_files": list(source), "other_files": list(other)[:50], "links": links[:20]}
    line |= stats(out, code)
    (out / "trial.json").write_text(json.dumps(line, indent=1))
    target = "trials.jsonl" if line["finished"] else "interrupted.jsonl"
    with open(results / target, "a") as f:
        f.write(json.dumps(line) + "\n")
    print(f"{ident}: {'finished' if line['finished'] else 'NO RESULT, repeat it'}{', hit the ' + line['capped'] + ' cap' if line['capped'] else ''}, "
          f"${line['cost_usd'] or 0:.2f}, {line['turns']} turns, {line['wall_s'] // 60} min, source: {line['source_files'] or 'NOTHING CHANGED'}, "
          f"other: {line['other_files']}")
    print(out)
    return 0 if line["finished"] else 1


if __name__ == "__main__":
    sys.exit(main())
