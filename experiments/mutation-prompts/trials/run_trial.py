#!/usr/bin/env python3
"""Run one attempt: a fresh agent, one library, one arm, rounds until the money is spent. Grading is separate (grade.py).

    run_trial.py <library> <general|mutants> --repeat 1 --model claude-haiku-5-5 --plan step1 --approved
    run_trial.py <library> <arm> --fake <program>      harness check: a scripted API in place of the model (check.py)

--approved is required because attempts cost money and Nathan approves them step by step.

The agent runs as `claude -p` on this machine, but every shell command it gives runs in a container (CLAUDE_CODE_SHELL_PREFIX): no network, no
credentials, no home folder, nothing but the workspace and its packages. Its file tools can't read the home folder or this repository.
One session gets one message per round. In the `mutants` arm, the mutants just shown are run against the agent's tests between two rounds.

Caps: $0.50, which ends the attempt wherever it is, and 120 minutes awake. The runner adds up the cost itself, because Claude Code shows an agent
the limit and what is left of it if it gets one: the pilot attempt stopped working when little was left. What is there at that moment is graded. An API or harness error
is no result: it goes to results/interrupted.jsonl and the attempt has to be repeated.

Claude Code replaces the conversation by a summary of it at about 77,000 tokens, because Haiku 5.5 costs five times as much for prompts over 100,000.
In step 1, 90% of the money went there. TASK.md in the workspace holds the current message and the rules, in case a summary leaves something out.

results/runs/<id>/ gets the transcript, the prompts and the changed files after each round. It isn't committed."""
import argparse
import contextlib
import datetime as dt
import json
import os
import queue
import random
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

import prompts
import workspace
from shared import CLAUDE, CONTAINER, DATA, IMAGE, PRICES, LIBS, REPO, ROOT, RUN, RUNS, SETTLE, SOCKET, WORK, cost_of, docker, judge, limits, stay_awake

RESULTS = ROOT / "results"
TOOLS = "Bash,Read,Edit,Write,Glob,Grep"
COMPACT_WINDOW = 110_000  # Claude Code summarizes about 33,000 tokens below this
TASK = "TASK.md"
MAX_ROUNDS = 30
IDLE_ROUNDS = 3  # rounds in a row without any change to a test
NOTE = ("Bash commands run in a Linux container with 4 CPUs and no network. The other tools see the same workspace. "
        "Scratch files: the session scratchpad directory is not available in this environment. Use $TMPDIR in Bash, or the workspace. "
        f"{TASK} in the workspace always holds your current task.")
SKIP = {".git", "node_modules", "coverage"}
# $1 is a whole shell invocation that ends with: && pwd -P >| /tmp/claude-<uid>/cwd-<id>. Claude Code reads that file to follow `cd`.
# The wait matters: for one second after a file is replaced on the Mac, the container still sees the old one.
WRAPPER = f'''#!/bin/bash
export DOCKER_HOST=unix://{SOCKET} DOCKER_CONFIG={RUN}/docker
/opt/homebrew/bin/docker exec -i -w / {CONTAINER} timeout -k 5 900 bash -c "sleep {SETTLE}; cd $(printf %q "$PWD") && mkdir -p /tmp/claude-$UID; $1"; code=$?
cwd="${{1##*>| }}"
case "$cwd" in /tmp/claude-*/cwd-*) /opt/homebrew/bin/docker exec {CONTAINER} cat "$cwd" > "$cwd" 2>/dev/null ;; esac
exit $code
'''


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


def refuse_if_leaky():
    """agents can read the system's temp folder, so step 0's clones and results must not be there"""
    tmp = Path(f"/private/tmp/claude-{os.getuid()}/s")
    found = [str(p) for d in (tmp.glob("*/scratchpad") if tmp.exists() else []) for n in ("libs", "fetched", "mine") if (p := d / n).exists()]
    if found:
        raise SystemExit(f"remove step 0's data from the temp folder first: {found}")


@contextlib.contextmanager
def environment(lib):
    """The workspace and its container. Both are gone afterwards."""
    refuse_if_busy()
    RUNS.mkdir(mode=0o700, exist_ok=True)
    try:
        workspace.extract(lib, WORK)
        time.sleep(2 * SETTLE)  # a container started right away may still see the previous attempt's folder, which is gone
        (RUN / "docker").mkdir()
        (RUN / "wrap").write_text(WRAPPER)
        (RUN / "wrap").chmod(0o755)
        (RUN / "settings.json").write_text(json.dumps(settings(), indent=1))
        leaks = workspace.verify(lib)
        docker("run", "-d", "--name", CONTAINER, "--network", "none", *limits(), *workspace.mounts(lib), "-w", "/", IMAGE, "sleep", "infinity")
        yield leaks
    finally:
        docker("rm", "-f", CONTAINER, check=False)
        shutil.rmtree(RUN, ignore_errors=True)


def template_files(lib):
    out = {}
    with tarfile.open(DATA / "templates" / f"{lib}.tar") as t:
        for m in t:
            rel = m.name.removeprefix("./")
            if m.isfile() and not SKIP & set(rel.split("/")):
                out[rel] = t.extractfile(m).read()
    return out


def changes(before):
    """{path: text, or null if deleted} of every file the agent changed. It never runs git in the agent's repository, because the agent
    controls that repository's configuration."""
    after = {}
    for d, dirs, names in os.walk(WORK):
        dirs[:] = [x for x in dirs if x not in SKIP and not os.path.islink(os.path.join(d, x))]
        for n in names:
            p = os.path.join(d, n)
            if p != str(WORK / TASK) and os.path.isfile(p) and not os.path.islink(p) and os.path.getsize(p) < 2_000_000:
                after[os.path.relpath(p, WORK)] = open(p, "rb").read()
    return {r: after[r].decode(errors="replace") if r in after else None for r in sorted(before.keys() | after.keys()) if before.get(r) != after.get(r)}


class Agent:
    """claude -p with one message per round. Its events arrive in a queue, and in agent.jsonl."""

    def __init__(self, claude, a, out, extra_env):
        # Claude Code's own variables would tie the attempt to the session that started it.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
        env |= {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_SHELL_PREFIX": str(RUN / "wrap"), "CLAUDE_CODE_SHELL": "/bin/bash", "DISABLE_AUTOUPDATER": "1",
                "CLAUDE_CODE_AUTO_COMPACT_WINDOW": str(COMPACT_WINDOW)} | extra_env
        cmd = [str(claude), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--settings", str(RUN / "settings.json"),
               "--safe-mode", "--strict-mcp-config", "--permission-mode", "acceptEdits", "--tools", TOOLS, "--allowedTools", TOOLS,
               "--append-system-prompt", NOTE, "--include-partial-messages", "--no-session-persistence", "--model", a.model, "--effort", a.effort]
        self.log, self.err = open(out / "agent.jsonl", "w"), open(out / "agent.stderr", "w")
        self.p = subprocess.Popen(cmd, start_new_session=True, cwd=WORK, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, errors="replace")
        self.q, self.events, self.model, self.budget = queue.Queue(), [], a.model, a.budget
        self.largest, self.summaries, self.failed_summaries = 0, 0, 0
        self.cost, self.reported, self.usage = 0.0, 0.0, {}  # cost: Claude Code's figure at the end of the last round, plus what we added up since
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            with contextlib.suppress(ValueError):
                e = json.loads(line)
                if isinstance(e, dict) and e.get("type") == "stream_event":
                    self.count(e.get("event") or {}, line)
                    continue
                self.log.write(line)
                self.log.flush()
                if isinstance(e, dict):
                    self.events.append(e)
                    self.count_summary(e)
                    if e.get("type") == "result":
                        self.reported = e.get("total_cost_usd") or 0
                        e["added_up_usd"], self.cost = self.cost, self.reported or self.cost
                        self.q.put(e)
        self.q.put(None)

    def count_summary(self, e):
        """The stream doesn't show the request for a summary, so its cost is estimated. The figure at the end of a round includes the real one."""
        if e.get("subtype") == "compact_boundary":
            m = e.get("compact_metadata") or {}
            self.summaries += 1
            self.cost += cost_of(self.model, {"cache_read_input_tokens": m.get("pre_tokens"), "output_tokens": m.get("post_tokens")})
        elif e.get("compact_result") == "failed":
            self.failed_summaries += 1

    def count(self, event, line):
        """adds up the cost, answer by answer, and stops everything once the money is spent"""
        if event.get("type") == "message_start":
            self.usage = dict(event["message"].get("usage") or {})
        elif event.get("type") == "message_delta":
            self.usage |= {k: v for k, v in (event.get("usage") or {}).items() if v is not None}
            self.cost += cost_of(self.model, self.usage)
            self.largest = max(self.largest, sum(self.usage.get(k) or 0 for k in ("cache_read_input_tokens", "cache_creation_input_tokens", "input_tokens")))
            self.log.write(line)
            if self.cost >= self.budget:
                self.log.flush()
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(self.p.pid, signal.SIGKILL)
                self.q.put("cost")

    def say(self, text):
        self.p.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}) + "\n")
        self.p.stdin.flush()

    def answer(self, seconds):
        """the result of the round, "cost" if the money is spent, "timeout" if the time is up, None if the program ended"""
        try:
            return self.q.get(timeout=max(seconds, 0.1))
        except queue.Empty:
            self.p.send_signal(signal.SIGINT)  # gives it the chance to report what it has cost
            with contextlib.suppress(queue.Empty):
                self.q.get(timeout=20)
            return "timeout"

    def close(self):
        with contextlib.suppress(OSError):
            self.p.stdin.close()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.p.wait(timeout=20)
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self.p.pid, signal.SIGKILL)
        self.p.wait()


def check_mutants(lib, files, now):
    """ids of the mutants just shown that the agent's tests catch"""
    own = {f: t for f, t in files.items() if f.startswith(LIBS[lib]["tests"])}
    r = judge({"library": lib, "files": own, "variants": [{"name": m["id"], "mutant": m} for m in now]})
    if "error" in r:
        return set(), r["error"]
    return {i for i, v in r["variants"].items() if any("/bugs/" not in t for t in v["caught"])}, None


def run_rounds(agent, a, out, before):
    lib, mutants = a.library, prompts.Mutants(a.library, a.repeat) if a.arm == "mutants" else None
    text, rounds, last, idle, end, started = prompts.first(lib, a.arm, a.repeat, mutants), [], {}, 0, None, time.monotonic()
    judging = 0
    while end is None:
        n = len(rounds) + 1
        (out / "prompts").mkdir(exist_ok=True)
        (out / "prompts" / f"{n:02}.md").write_text(text)
        task = WORK / TASK
        with contextlib.suppress(OSError):
            task.unlink()  # never write through a link the agent may have put there
        task.write_text(text if n == 1 else f"{text}\n\n{prompts.frame(lib, a.repeat)}")
        t0 = time.monotonic()
        try:
            agent.say(text)
        except OSError:
            return rounds, "error", judging
        r = agent.answer(a.minutes * 60 - (time.monotonic() - started - judging))
        files = changes(before)
        (out / "rounds").mkdir(exist_ok=True)
        (out / "rounds" / f"{n:02}.json").write_text(json.dumps(files))
        ok = isinstance(r, dict)
        rounds.append({"cost_usd": round(agent.cost, 6), "reported_usd": r.get("total_cost_usd") if ok else None, "added_up_usd": r.get("added_up_usd") if ok else None, "seconds": round(time.monotonic() - t0), "ended": r.get("subtype") if ok else str(r),
                       "changed": files != last, "shown_so_far": list(mutants.shown) if mutants else []})
        idle, last = 0 if files != last else idle + 1, files
        if r == "timeout":
            end = "time"
        elif r == "cost" or agent.cost >= a.budget:
            end = "cost"
        elif not ok:
            end = "error"
        elif r.get("is_error") or r.get("subtype") != "success":
            end = "error"
        elif idle >= IDLE_ROUNDS:
            end = "idle"
        elif n >= MAX_ROUNDS:
            end = "rounds"
        else:
            dead, claimed = set(), set()
            if mutants:
                t0 = time.monotonic()
                dead, why = check_mutants(lib, files, mutants.now)
                claimed = {int(x) for x in re.findall(r"^\W*(?:change\W*)?(\d+)\b", files.get(prompts.equivalent(lib)) or "", re.M | re.I)}
                rounds[-1] |= {"shown": [m["id"] for m in mutants.now], "caught": sorted(dead), "called_equivalent": sorted(i for i, k in mutants.number.items() if k in claimed)}
                if why:
                    rounds[-1]["judge"] = str(why)[:500]
                judging += time.monotonic() - t0
            text = prompts.later(lib, a.arm, mutants, dead, claimed)
    return rounds, end, judging


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("library", choices=LIBS)
    ap.add_argument("arm", choices=["general", "mutants"])
    ap.add_argument("--repeat", type=int, default=1, help="decides the order of the functions and the mutants")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--effort", default="high")
    ap.add_argument("--budget", type=float, default=0.5)
    ap.add_argument("--minutes", type=float, default=120)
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
    if a.model not in PRICES:
        raise SystemExit(f"no prices for {a.model} in shared.py, so the runner couldn't stop it at the limit")
    if a.approved:
        refuse_if_leaky()
    for sig in (signal.SIGTERM, signal.SIGHUP):  # so that environment() cleans up
        signal.signal(sig, lambda *_: sys.exit(1))
    stay_awake()

    refuse_if_busy()
    results = Path(a.results)
    started = dt.datetime.now(dt.timezone.utc)
    ident = f"{started:%Y%m%dT%H%M%SZ}-{a.library}-{a.arm}-{random.randrange(10000):04d}"
    out = results / "runs" / ident
    out.mkdir(parents=True)
    line = {"id": ident, "library": a.library, "arm": a.arm, "repeat": a.repeat, "plan": a.plan, "model": a.model, "effort": a.effort, "budget": a.budget,
            "minutes": a.minutes, "started": f"{started:%Y-%m-%dT%H:%M:%SZ}"}
    with environment(a.library) as leaks:
        clock, before = time.time(), template_files(a.library)
        agent = Agent(claude, a, out, a.fake_env)
        try:
            rounds, end, judging = run_rounds(agent, a, out, before)
        finally:
            agent.close()
        docker("rm", "-f", CONTAINER, check=False)  # nothing may change files any more
        files = changes(before)
        (out / "rounds" / f"{len(rounds):02}.json").write_text(json.dumps(files))
        shutil.copy(RUN / "settings.json", out)
    ends = [e for e in agent.events if e.get("type") == "result"]
    init = next((e for e in agent.events if e.get("subtype") == "init"), {})
    calls = [c for e in agent.events if e.get("type") == "assistant" for c in e["message"]["content"] if c.get("type") == "tool_use"]
    tests = [f for f in files if f.startswith(LIBS[a.library]["tests"])]
    line |= {"finished": end != "error" and bool(calls), "end": end, "wall_s": round(time.time() - clock), "judging_s": round(judging), "workspace": leaks,
             "cost_usd": round(agent.cost, 6), "turns": sum(e.get("num_turns") or 0 for e in ends), "tool_calls": len(calls),
             "largest_prompt": agent.largest, "summaries": agent.summaries, "failed_summaries": agent.failed_summaries,
             "rounds": rounds, "shown": rounds[-1]["shown_so_far"], "test_files": tests, "other_files": [f for f in files if f not in tests][:50],
             "model_reported": init.get("model"), "tools": init.get("tools"), "connectors": init.get("mcp_servers"), "claude_code": init.get("claude_code_version"),
             "permission_denials": sum(len(e.get("permission_denials") or []) for e in ends[-1:]), "final_message": ((ends[-1].get("result") if ends else "") or "")[:3000]}
    (out / "trial.json").write_text(json.dumps(line, indent=1))
    with open(results / ("trials.jsonl" if line["finished"] else "interrupted.jsonl"), "a") as f:
        f.write(json.dumps({k: v for k, v in line.items() if k != "final_message"}) + "\n")
    print(f"{ident}: {'finished' if line['finished'] else 'NO RESULT, repeat it'}, ended by {end}, ${line['cost_usd'] or 0:.3f}, {len(rounds)} rounds, "
          f"{line['wall_s'] // 60} min, {len(line['shown'])} mutants shown, {agent.summaries} summaries, largest prompt {agent.largest:,}, tests: {tests or 'NOTHING CHANGED'}, other: {line['other_files']}")
    print(out)
    return 0 if line["finished"] else 1


if __name__ == "__main__":
    sys.exit(main())
