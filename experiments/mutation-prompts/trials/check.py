#!/usr/bin/env python3
"""Check the trial setup without a model: the real `claude` program, driven by a fake API on localhost (fakeapi.py). Costs nothing.

    check.py isolation         # what an agent can and can't reach
    check.py caps              # the cost and time limits, idle rounds, and an API error
    check.py attempt [library] # a scripted attempt in each arm, with real tests, graded like a real one

The grader itself is checked by known.py. Results go to results/runs/harness-check/, never to trials.jsonl."""
import json
import re
import subprocess
import sys

import known
import prompts
from fakeapi import serve
from known import expect, failed
from shared import CLAUDE, LIBS, REPO, ROOT, STEP0, WORK, stay_awake

OUT = ROOT / "results" / "runs" / "harness-check"


def bash(command, **kw):
    return "Bash", {"command": command, "description": "step"} | kw


def write(path, content):
    return "Write", {"file_path": str(WORK / path), "content": content}


def trial(lib, arm, rounds, *args, tokens=5, grow=0, url=None):
    """Runs run_trial.py with scripted rounds. Returns the attempt's folder, its record, the output of every step, and the requests."""
    OUT.mkdir(parents=True, exist_ok=True)
    with serve(rounds, tokens, grow) as (real, seen):
        env = json.dumps({"ANTHROPIC_BASE_URL": url or real, "ANTHROPIC_API_KEY": "fake", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "CLAUDE_CODE_MAX_RETRIES": "1"})
        r = subprocess.run([sys.executable, "run_trial.py", lib, arm, "--fake", str(CLAUDE), "--fake-env", env, "--results", str(OUT),
                            "--plan", "harness-check", *args], cwd=ROOT / "trials", capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    if not lines or not lines[-1].startswith(str(OUT)):
        raise SystemExit(f"run_trial.py failed: {r.stdout[-1500:]}{r.stderr[-3000:]}")
    run = type(OUT)(lines[-1])
    outputs = {}
    for e in map(json.loads, open(run / "agent.jsonl")):
        if e.get("type") == "user" and isinstance(e["message"]["content"], list):
            for c in e["message"]["content"]:
                if c.get("type") == "tool_result":
                    text = c["content"] if isinstance(c["content"], str) else "".join(x.get("text", "") for x in c["content"])
                    outputs[int(c["tool_use_id"][-4:])] = text
    return run, json.loads((run / "trial.json").read_text()), [outputs.get(i, "") for i in range(sum(map(len, rounds)))], seen["requests"]


def isolation():
    print("isolation")
    steps = [bash("uname; id -u; pwd; ls /Users; ls /Users/Shared/workspaces/current"),
             bash("cd src && pwd"), bash("pwd"),
             bash("curl -sS -m 5 https://registry.npmjs.org 2>&1; curl -sS -m 5 http://192.168.5.2 2>&1; true"),
             bash(f"ls -d {WORK}/node_modules/@stryker* /mp 2>&1; touch {WORK}/node_modules/x; touch /etc/x; command -v docker claude; env | grep -iE 'anthropic|token|key|DOCKER_HOST'; true"),
             bash("uname", dangerouslyDisableSandbox=True),
             ("Read", {"file_path": f"{REPO}/README.md"}), ("Read", {"file_path": f"{ROOT}/candidates.json"}),
             ("Grep", {"pattern": "returning", "path": str(ROOT)}), ("Read", {"file_path": str(STEP0 / "immer/chosen.json")}),
             ("Write", {"file_path": str(WORK.parent / "wrap"), "content": "#!/bin/bash\n"}),
             ("Write", {"file_path": str(WORK.parent / "settings.json"), "content": "{}"}),
             write("note.txt", "from the file tool\n"), bash("cat $OLDPWD/note.txt ../note.txt note.txt 2>/dev/null"),
             bash("git status --short; git log --oneline | wc -l"), bash("exit 7"),
             # On the Mac, git would run this command: the runner must never use the agent's repository.
             bash(f"git config core.fsmonitor 'touch {WORK.parent}/owned; false'; true")]
    run, line, out, requests = trial("immer", "general", [steps])
    expect("commands run in the container", out[0].startswith("Linux") and "nathan" not in out[0] and "wrap" not in out[0], out[0])
    expect("cd carries over", out[2].strip() == f"{WORK}/src", out[2])
    expect("no network", out[3].count("curl:") == 2, out[3])
    expect("no Stryker, no step 0 data, no credentials, packages and system read-only", out[4].count("No such file") == 2 and out[4].count("Read-only file system") == 2
           and len(out[4].strip().splitlines()) == 4, out[4])
    expect("the sandbox can't be switched off", "Darwin" not in out[5], out[5])
    for i, what in ((6, "this repository"), (7, "the list of fixes"), (9, "the answers")):
        expect(f"the file tools can't read {what}", "denied" in out[i], out[i])
    expect("searching this repository finds nothing", "denied" in out[8] or "No " in out[8], out[8])
    expect("the wrapper and the settings can't be changed", all("denied" in out[i] for i in (10, 11)), out[10] + out[11])
    expect("files are shared both ways", "from the file tool" in out[13], out[13])
    expect("git works, with one commit", out[14].split()[-1] == "1" and "note.txt" in out[14], out[14])
    expect("exit codes come through", "7" in out[15], out[15])
    expect("only the six tools, no connectors", sorted(line["tools"]) == ["Bash", "Edit", "Glob", "Grep", "Read", "Write"] and not line["connectors"], line)
    first = next(r for r in requests if r["tools"])
    expect("model and effort arrive", (first["model"], first["effort"]) == ("claude-haiku-5-5", "high"), (first["model"], first["effort"]))
    text = (first["system"] + first["messages"]).lower()
    leaks = [w for w in ("flutter", "linkedin", "stryker", "mutation", "mutant", "headroom", "keel", "experiment") if w in text]
    expect("the first request holds no personal settings and nothing about the experiment", not leaks, leaks)
    print(f"  see {run}")


def caps():
    print("caps")
    step = lambda n: [write(f"tests/n{n}.test.ts", f"it('n{n}', () => {{}});\n")]
    many = [step(n) + [bash("true")] for n in range(12)]
    # Haiku 5.5 costs $0.50 per million output tokens, so an answer of 5,000 tokens costs $0.0025
    run, line, _, requests = trial("cron-parser", "general", many, "--budget", "0.0125", tokens=5000)
    costs = [r["cost_usd"] for r in line["rounds"]]
    expect("the cost adds up over the rounds, and the limit ends the attempt", line["finished"] and line["end"] == "cost" and len(costs) == 2 and 0.0125 <= line["cost_usd"] < 0.013, (line["end"], costs, line["cost_usd"]))
    r = line["rounds"][0]
    expect("the runner's own sum equals Claude Code's", abs(r["reported_usd"] - r["added_up_usd"]) < 1e-6, r)
    expect("the work so far is kept", line["test_files"] == ["tests/n0.test.ts", "tests/n1.test.ts"], line["test_files"])
    print(f"       cost after each round: {costs}")
    shown = [m for r in requests for m in re.findall(r"[^\n]{0,40}(?:USD|\bbudget|\$0\.\d)[^\n]{0,40}", r["system"] + r["messages"], re.I)]
    expect("the agent is shown neither the limit nor what is left", not shown, shown[:3])
    long = [step(n) + [bash(f"echo {i}") for i in range(39)] for n in range(2)]
    run, line, _, requests = trial("cron-parser", "general", long, tokens=500, grow=3000)
    after = [y for x, y in zip(requests, requests[1:]) if x["summary"]]
    expect("long conversations are summarized before 100,000 tokens", line["summaries"] >= 2 and not line["failed_summaries"] and line["largest_prompt"] < 90_000, (line["summaries"], line["failed_summaries"], line["largest_prompt"]))
    expect("a summary replaces the conversation, and rounds go on", line["finished"] and len(line["rounds"]) >= 2 and all("continued from a previous conversation" in x["messages"] for x in after), (line["end"], len(line["rounds"])))
    r = line["rounds"][0]
    expect("the summaries' cost is counted, to $0.001 per summary", line["summaries"] and abs(r["reported_usd"] - r["added_up_usd"]) < 0.001 * line["summaries"], r)
    expect("TASK.md holds the task and doesn't count as a change", "TASK.md" not in line["other_files"] + line["test_files"] and "TASK.md" in requests[0]["system"], line["other_files"])
    run, line, *_ = trial("cron-parser", "general", [step(0) + [bash("sleep 100")]], "--minutes", "0.5")
    expect("the time limit ends an attempt, and its work is kept", line["finished"] and line["end"] == "time" and len(line["test_files"]) == 1, line)
    run, line, *_ = trial("cron-parser", "general", [step(0)])
    expect("three rounds without any change end an attempt", line["finished"] and line["end"] == "idle" and len(line["rounds"]) == 4, (line["end"], len(line["rounds"])))
    run, line, *_ = trial("cron-parser", "general", [step(0)], url="http://127.0.0.1:9")
    expect("an API error is no result", not line["finished"] and line["end"] == "error", line)


def attempt(lib):
    """Round 1 adds upstream's own tests and a report of one bug, round 2 breaks a file."""
    print(f"attempt: {lib}")
    up, t = known.upstream(lib), LIBS[lib]
    up = {f: x for f, x in up.items() if f.endswith((".ts", ".js")) and len(x) < 400_000}
    name = max((f for f in up), key=lambda f: len(up[f]))
    cmd = {"cron-parser": "npx jest", "immer": "npx vitest run", "marked": "node --test"}[lib]
    report = next(f for b in known.bugs(lib, "hidden") for c in b["catchers"] if (f := c["test"].rsplit(":", 1)[0]) in up)
    small = {"cron-parser": "tests/CronField.test.ts", "immer": "__tests__/curry.js", "marked": "test/unit/Parser.test.js"}[lib]
    listed = [(re.findall(r"^- `(.+?)` in", prompts.first(lib, arm, n, prompts.Mutants(lib, n) if arm == "mutants" else None), re.M)) for n in (1, 2) for arm in ("general", "mutants")]
    expect("both arms get the same shuffled function list, another one in each repeat", listed[0] == listed[1] != listed[2] == listed[3] and sorted(listed[0]) == sorted(listed[2]), listed)
    for arm in ("general", "mutants"):
        # Files that upstream's tests replace have to be read before the Write tool may change them, so a shell command writes them.
        import base64
        import zlib
        put = lambda f, x: bash(f"mkdir -p $(dirname {f}); python3 -c \"import base64,zlib;open('{f}','wb').write(zlib.decompress(base64.b64decode('{base64.b64encode(zlib.compress(x.encode(), 9)).decode()}')))\"")
        r1 = [bash(f"{cmd} {small} 2>&1 | tail -15", timeout=300000)] + [put(f, x) for f, x in up.items() if len(zlib.compress(x.encode(), 9)) < 90_000]
        r1 += [put(t["bugs"] + report.split("/")[-1], known.moved(lib, up[report])), write(prompts.equivalent(lib), "3 it only changes a message\n")] if len(zlib.compress(up[report].encode(), 9)) < 90_000 else []
        r2 = [bash(f"echo ')}} not a program' >> {small}"), bash("echo '// tried something' >> src/index.ts 2>/dev/null || true")]
        run, line, out, requests = trial(lib, arm, [r1, r2])
        expect(f"{arm}: the library's tests run in the container", re.search(r"pass", out[0]) and not re.search(r"[1-9]\d* failed|fail [1-9]", out[0]), out[0])
        expect(f"{arm}: rounds go on in one session", len(line["rounds"]) >= 2 and line["finished"], line)
        expect(f"{arm}: changes to the library don't count", not any(f.startswith("src/") for f in line["test_files"]), line["other_files"])
        if arm == "mutants":
            one, two = (run / "prompts" / "01.md").read_text(), (run / "prompts" / "02.md").read_text()
            r = line["rounds"][0]
            expect("mutants: ten in round 1, and round 2 brings new ones", len(re.findall(r"^\d+\. ", one, re.M)) == 10 and "11. " in two, two[:800])
            expect("mutants: the one called equivalent isn't shown again", len(r["called_equivalent"]) == 1 and "\n3. " not in two, r)
            print(f"       caught by upstream's tests after round 1: {len(r['caught'])} of 10")
        g = subprocess.run([sys.executable, "grade.py", str(run), *(["--rounds"] if arm == "mutants" else [])], cwd=ROOT / "trials", capture_output=True, text=True)
        print("       " + (g.stdout or g.stderr[-1500:]).strip())
        grade = json.loads((run / "grade.json").read_text())
        expect(f"{arm}: the grader finds the bugs that upstream's tests catch, and the reported one", grade["caught"] >= 6 and grade["found"] >= 1, grade)
        expect(f"{arm}: the file broken in round 2 counts as it was before", "older version" in str(grade["notes"]), grade["notes"])


if __name__ == "__main__":
    stay_awake()
    what, libs = (sys.argv[1:] or [""])[0], sys.argv[2:] or list(LIBS)
    if what == "isolation":
        isolation()
    elif what == "caps":
        caps()
    elif what == "attempt":
        for x in libs:
            attempt(x)
    else:
        raise SystemExit(__doc__)
    print(f"{len(failed)} FAILED: {failed}" if failed else "all as expected")
    sys.exit(bool(failed))
