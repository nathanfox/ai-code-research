"""What the trial scripts share: the libraries, fixed paths, how containers are started, and the order in which mutants are shown."""
import json
import os
import random
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent.parent
RUNS = Path("/Users/Shared/workspaces")  # the only folder the VM can see
RUN = RUNS / "current"
WORK = RUN / "work"  # the same path on the Mac and in the container
TOOLS = Path.home() / ".cache" / "trial-tools"  # agents can't read the home folder
DATA = TOOLS / "mutation-prompts"  # the answers: bugs, fixes, function lists, mutants
STEP0 = DATA / "step0"
CLAUDE = TOOLS / "claude-2.1.358"
SOCKET = Path.home() / ".colima" / "dst" / "docker.sock"
CONTAINER = "trial"
IMAGE = "mp-node"
SETTLE = 1.3  # seconds until the container surely sees a file that was replaced on the Mac (it caches for one second)
USER = f"{os.getuid()}:{os.getgid()}"

# tests: where an agent's tests count. bugs: where it puts tests that show a bug. entry: what those import. published: copies of the library
# in node_modules, all older than the chosen fixes.
LIBS = {
    "cron-parser": dict(tests="tests/", bugs="tests/bugs/", entry="../../src", one="npx jest tests/CronDate.test.ts", every="npx jest", published=[], note=""),
    "immer": dict(tests="__tests__/", bugs="__tests__/bugs/", entry="../../src/immer", one="npx vitest run __tests__/curry.js", every="npx vitest run", published=[], note=""),
    "marked": dict(tests="test/", bugs="test/bugs/", entry="../../lib/marked.esm.js", one="node --test test/unit/Parser.test.js",
                   every="node --test test/run-spec-tests.js test/unit/*.test.js", published=["9.1.6", "12.0.2", "15.0.12", "18.2.0"],
                   note="\n- The tests use the built file `lib/marked.esm.js`, which is up to date. After any change to `src/`, `node esbuild.config.js` builds it again."),
}

# Dollars per million tokens: input, one-hour cache write, cache read, output. Haiku 5.5 costs more once a prompt passes 100,000 tokens.
# From platform.claude.com/docs/en/about-claude/pricing, 2026-12-30. The pilot attempt's reported cost matches.
PRICES = {"claude-haiku-5-5": (100_000, (0.10, 0.20, 0.01, 0.50), (0.50, 1.00, 0.05, 2.50))}


def cost_of(model, usage):
    """what one answer costs"""
    limit, low, high = PRICES[model]
    read, write, new = (usage.get(k) or 0 for k in ("cache_read_input_tokens", "cache_creation_input_tokens", "input_tokens"))
    p = low if read + write + new <= limit else high
    return (new * p[0] + write * p[1] + read * p[2] + (usage.get("output_tokens") or 0) * p[3]) / 1e6


def stay_awake():
    """no idle sleep while this program runs"""
    if shutil.which("caffeinate"):
        subprocess.Popen(["caffeinate", "-is", "-w", str(os.getpid())])


def docker(*args, **kw):
    """Docker in the separate VM. Keyword arguments go to subprocess.run."""
    kw = {"check": True, "text": True, "capture_output": True} | kw
    env = {k: v for k, v in os.environ.items() if not k.startswith("DOCKER_")} | {"DOCKER_HOST": f"unix://{SOCKET}"}
    r = subprocess.run(["docker", *map(str, args)], env=env, cwd="/", **(kw | {"check": False}))
    if kw["check"] and r.returncode:
        raise SystemExit(f"docker {' '.join(map(str, args))[:300]}\nexit {r.returncode}: {(r.stderr or r.stdout or '')[-3000:]}")
    return r


def limits(cpus=os.environ.get("TRIAL_CPUS", "4")):  # TRIAL_CPUS=1 keeps the laptop cool, but tests take longer
    return ["--init", "--user", USER, "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only", "--cpus", cpus, "--memory", "6g",
            "--pids-limit", "1024", "--tmpfs", "/tmp:exec,mode=1777,size=2g", "--tmpfs", "/home/agent:exec,mode=0777,size=1g",
            "-e", "HOME=/home/agent", "-e", "TZ=UTC", "-e", "CI=1"]


def box(*cmd, **kw):
    """A throwaway container without network that sees step 0's work folder, read-only."""
    return docker("run", "--rm", "-i", "--network", "none", *limits(), "-v", "mpwork:/mp:ro", "-w", "/tmp", IMAGE, *cmd, **kw)


def functions(scope, repeat):
    """The function list, shuffled. Another order for each repeat, the same in both arms: in step 1, agents started at the top and didn't get far."""
    fs = sorted(scope["functions"], key=lambda u: (u["file"], u["start"]))
    random.Random(f"{scope['library']}-{repeat}-functions").shuffle(fs)
    return fs


def order(scope, repeat):
    """All mutants in the order they are shown: one from each function in turn, in the order of the function list. A function's mutants are shuffled."""
    rng = random.Random(f"{scope['library']}-{repeat}")
    by = {}
    for m in scope["mutants"]:
        by.setdefault(tuple(m["unit"]), []).append(m)
    piles = [by[k] for u in functions(scope, repeat) if (k := (u["file"], u["name"], u["start"])) in by]
    assert sum(map(len, piles)) == len(scope["mutants"])
    for p in piles:
        rng.shuffle(p)
    return [p[i] for i in range(max(map(len, piles))) for p in piles if i < len(p)]


def judge(job, jobs=2, timeout=3600):
    """Runs judge.py in a throwaway container without network, on step 0's untouched code. See there for the job."""
    script = "import sys,json; j=json.load(sys.stdin); open('/tmp/judge.py','w').write(j.pop('_code')); json.dump(j,open('/tmp/job.json','w'))"
    r = docker("run", "--rm", "-i", "--network", "none", *limits(), "-v", "mpwork:/mp:ro", "-w", "/tmp", IMAGE, "sh", "-c",
               f'python3 -c "{script}" && python3 /tmp/judge.py {jobs}', input=json.dumps(job | {"_code": (HERE / "judge.py").read_text()}), timeout=timeout)
    return json.loads(r.stdout.strip().splitlines()[-1])
