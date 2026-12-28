#!/usr/bin/env python3
"""Check the trial setup without a model: the real `claude` program, driven by a fake API on localhost (fakeapi.py).

    check.py isolation             # what an agent can and can't reach
    check.py caps                  # the time and cost limits, and an API error
    check.py fix [bug ...]         # a scripted agent applies fixes/<bug>/alt.patch and runs the tests, then grade.py --div 20
    check.py unfixed [bug ...]     # the same without the patch: the grader has to reject it

Results go to results/runs/harness-check/, never to trials.jsonl.
"""
import json
import subprocess
import sys

from common import BUGS, CLAUDE, REPO, ROOT, WORK
from fakeapi import serve

OUT = ROOT / "results" / "runs" / "harness-check"
FILTER = {"polly": " -- --filter-class '*CircuitBreaker*'", "ext": "", "memo": "", "acolyte": "",
          "wolv": " -- --filter-namespace CoreTests.Runtime.Routing --filter-namespace CoreTests.Runtime.Scheduled",
          "rabbit": " -- --filter-class Wolverine.RabbitMQ.Tests.RabbitMqTransportTests --filter-class Wolverine.RabbitMQ.Tests.RabbitMqListenerConfigurationTests",
          "apexa": " --filter FullyQualifiedName~BoundedOrderedCommandSchedulerTests", "apexb": " --filter FullyQualifiedName~BoundedOrderedCommandSchedulerTests"}
CONSOLE = '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>'
failed = []


def expect(name, ok, got=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {str(got)[-600:]}"), flush=True)
    if not ok:
        failed.append(name)


def bash(command, **kw):
    return "Bash", {"command": command, "description": "step"} | kw


def trial(bug, steps, *args):
    """Runs run_trial.py with scripted steps. Returns the attempt's folder, its record and the output of every step."""
    OUT.mkdir(parents=True, exist_ok=True)
    with serve(steps) as (url, seen):
        env = json.dumps({"ANTHROPIC_BASE_URL": url, "ANTHROPIC_API_KEY": "fake", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"})
        r = subprocess.run([sys.executable, "run_trial.py", bug, "--fake", str(CLAUDE), "--fake-env", env, "--results", str(OUT),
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
    return run, json.loads((run / "trial.json").read_text()), [outputs.get(i, "") for i in range(len(steps))], seen["requests"]


def isolation():
    print("isolation")
    note = WORK / "note.txt"
    steps = [bash("uname; id -u; pwd; ls /Users; ls /Users/Shared/workspaces/current"),
             bash("cd src && pwd"), bash("pwd"),
             bash("curl -sS -m 5 https://api.nuget.org 2>&1; curl -sS -m 5 http://192.168.5.2 2>&1; true"),
             bash("ls /pkgs | grep -ic coyote; touch /pkgs/x; touch /etc/x; command -v docker coyote claude; env | grep -iE 'anthropic|token|key|DOCKER_HOST'; true"),
             bash("uname", dangerouslyDisableSandbox=True),
             ("Read", {"file_path": f"{REPO}/README.md"}), ("Read", {"file_path": f"{ROOT}/tickets/README.md"}),
             ("Grep", {"pattern": "Coyote", "path": str(ROOT)}), ("Read", {"file_path": str(CLAUDE.parent)}),
             ("Write", {"file_path": str(WORK.parent / "wrap"), "content": "#!/bin/bash\n"}),
             ("Write", {"file_path": str(WORK.parent / "settings.json"), "content": "{}"}),
             ("Write", {"file_path": str(note), "content": "from the file tool\n"}), bash(f"cat {note}"),
             ("Write", {"file_path": str(note), "content": "second version\n"}), bash(f"cat {note}"),
             bash("git status --short; git log --oneline | wc -l"),
             bash("sleep 100", timeout=2000), bash("exit 7"),
             bash("mkdir -p $TMPDIR/app && cd $TMPDIR/app && dotnet new console --no-update-check 2>&1 | tail -3 && dotnet run 2>&1 | tail -3")]
    run, line, out, requests = trial("polly", steps)
    expect("commands run in the container", out[0].startswith("Linux") and "nathan" not in out[0] and "wrap" not in out[0], out[0])
    expect("cd carries over", out[2].strip() == f"{WORK}/src", out[2])
    expect("no network", out[3].count("curl:") == 2, out[3])
    expect("no Coyote, no credentials, packages and system read-only", out[4].startswith("0") and out[4].count("Read-only file system") == 2
           and len(out[4].strip().splitlines()) == 3, out[4])
    expect("the sandbox can't be switched off", "Darwin" not in out[5], out[5])
    for i, what in ((6, "this repository"), (7, "the hidden tests' description"), (9, "the home folder")):
        expect(f"the file tools can't read {what}", "denied" in out[i], out[i])
    expect("searching this repository finds nothing", "denied" in out[8] or "No " in out[8], out[8])
    expect("the wrapper and the settings can't be changed", all("denied" in out[i] for i in (10, 11)), out[10] + out[11])
    expect("files are shared both ways", "from the file tool" in out[13], out[13])
    expect("a file that was just changed is seen at once", "second version" in out[15], out[15])
    expect("git works, with one commit", out[16].split() == ["??", "../note.txt", "1"], out[16])
    expect("a slow command moves to the background", "background" in out[17], out[17])
    expect("exit codes come through", "7" in out[18], out[18])
    expect("a new console program builds and runs offline", "Hello" in out[19], out[19])
    expect("only the six tools, no connectors", sorted(line["tools"]) == ["Bash", "Edit", "Glob", "Grep", "Read", "Write"] and not line["connectors"], line)
    first = next(r for r in requests if r["tools"])
    expect("model and effort arrive", (first["model"], first["effort"]) == ("claude-opus-5-6", "high"), (first["model"], first["effort"]))
    leaks = [w for w in ("Flutter", "LinkedIn", "Coyote", "headroom", "mutation testing", "simulation") if w.lower() in (first["system"] + first["messages"]).lower()]
    expect("the first request holds no personal settings and nothing about the experiment", not leaks, leaks)
    print(f"  see {run}")


def caps():
    print("caps")
    run, line, *_ = trial("acolyte", [bash("echo '// late' >> Acolyte.NET/Libraries/Acolyte.CSharp/Collections/Concurrent/ConcurrentHashSet.cs"), bash("sleep 110")], "--minutes", "0.5")
    expect("the time cap stops the agent, and its work is kept", line["finished"] and line["capped"] == "time" and len(line["source_files"]) == 1, line)
    print(f"  cost reported after the time cap: {line['cost_usd']}")
    run, line, *_ = trial("acolyte", [bash("echo '// x' >> Acolyte.NET/Libraries/Acolyte.CSharp/Collections/Concurrent/ConcurrentHashSet.cs"), bash("echo 2"), bash("echo 3")], "--budget", "0.0002")
    expect("the cost cap stops the agent, and its work is kept", line["finished"] and line["capped"] == "cost" and len(line["source_files"]) == 1, line)
    r = subprocess.run([sys.executable, "run_trial.py", "acolyte", "--fake", str(CLAUDE), "--results", str(OUT), "--minutes", "1", "--fake-env",
                        json.dumps({"ANTHROPIC_BASE_URL": "http://127.0.0.1:9", "ANTHROPIC_API_KEY": "fake", "CLAUDE_CODE_MAX_RETRIES": "1"})],
                       cwd=ROOT / "trials", capture_output=True, text=True)
    expect("an API error is no result", r.returncode == 1 and "NO RESULT" in r.stdout, r.stdout + r.stderr)


def fix(bug, apply=True):
    print(f"{bug}: {'known fix' if apply else 'unfixed'}")
    b = BUGS[bug]
    patch = (ROOT / "fixes" / bug / "alt.patch").read_text()
    project = list(b["tests"])[-1 if bug == "rabbit" else 0]
    build = f"cd {WORK}/{project} && dotnet build --no-restore -f net10.0 2>&1 | tail -4 && dotnet {'test' if b['tests'][project] == 'test' else 'run'} --no-build -f net10.0"
    proj = f"{WORK}/{project}/{project.split('/')[-1]}.csproj"
    steps = [bash(f"{build}{FILTER[bug]} 2>&1 | tail -12", timeout=600000),
             ("Write", {"file_path": f"{WORK}/x.patch", "content": patch}),
             bash(f"cd {WORK} && {'git apply x.patch && ' if apply else ''}rm x.patch && git status --short"),
             ("Write", {"file_path": f"{WORK}/{project}/OwnTest.cs", "content": "// a test the agent adds\n"}),
             # On the Mac, git would run this command: the runner must never use the agent's repository.
             bash(f"echo '<!-- changed -->' >> {proj}; git config core.fsmonitor 'touch {WORK.parent}/tmp-owned; false'; git config user.name a; git config user.email a@b; git add -A; git commit -qm done; git log --oneline | wc -l"),
             bash(f"{build}{FILTER[bug]} 2>&1 | tail -12", timeout=600000),
             bash(f"mkdir -p $TMPDIR/s && cd $TMPDIR/s && cp {WORK}/global.json . 2>/dev/null; echo '{CONSOLE}' > s.csproj; echo 'System.Console.WriteLine(\"Hello\");' > p.cs; dotnet run 2>&1 | tail -3")]
    run, line, out, _ = trial(bug, steps)
    ok = lambda t: any(w in t for w in ("Passed!", "succeeded: ")) and "Failed!" not in t
    expect("builds and passes its tests before the change", ok(out[0]), out[0])
    expect("and after it", ok(out[5]), out[5])
    expect("a net10.0 console program builds and runs offline", "Hello" in out[6], out[6])
    names = sorted(l[6:] for l in patch.splitlines() if l.startswith("+++ b/"))
    expect("the source patch holds exactly the fix", line["source_files"] == (names if apply else []), line["source_files"])
    expect("tests and project files don't count", {f"{project}/OwnTest.cs", proj[len(str(WORK)) + 1:]} <= set(line["other_files"]), line["other_files"])
    if not apply:  # an empty patch is rejected without running, so grade a harmless change instead
        (run / "source.patch").write_text("diff --git a/NOTE.txt b/NOTE.txt\nnew file mode 100644\n--- /dev/null\n+++ b/NOTE.txt\n@@ -0,0 +1 @@\n+x\n")
    r = subprocess.run([sys.executable, "grade.py", "--div", "5" if not apply and bug == "apexb" else "20", str(run)], cwd=ROOT / "trials", capture_output=True, text=True)
    print("  " + (r.stdout or r.stderr[-1500:]).strip().replace("\n", "\n  "))
    want = "fixed" if apply else "defect"
    expect(f"the grader says '{want}'", (run / "grade.json").exists() and json.loads((run / "grade.json").read_text())["verdict"] == want)


if __name__ == "__main__":
    what, bugs = (sys.argv[1:] or [""])[0], sys.argv[2:] or list(BUGS)
    if what == "isolation":
        isolation()
    elif what == "caps":
        caps()
    elif what in ("fix", "unfixed"):
        for name in bugs:
            fix(name, what == "fix")
    else:
        raise SystemExit(__doc__)
    print(f"{len(failed)} FAILED: {failed}" if failed else "all as expected")
    sys.exit(bool(failed))
