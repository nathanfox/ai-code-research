"""What the trial scripts share: the eight bugs, fixed paths, and how containers are started."""
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent.parent
# The only folder the VM can see. The workspace always has the same path, on the Mac and in the container, so
# the paths that `dotnet restore` writes into obj/ stay valid.
RUNS = Path("/Users/Shared/workspaces")
RUN = RUNS / "current"
WORK = RUN / "work"
TOOLS = Path.home() / ".cache" / "trial-tools"  # agents can't read the home folder
TEMPLATES = TOOLS / "templates"
CLAUDE = TOOLS / "claude-2.1.358"  # a pinned copy: Opus 5.6 needs 2.1.354 or later
SOCKET = Path.home() / ".colima" / "dst" / "docker.sock"
CONTAINER = "trial"
SETTLE = 1.3  # seconds until the container surely sees a file that was replaced on the Mac (it caches for one second)
USER = f"{os.getuid()}:{os.getgid()}"

_WOLVERINE = dict(source=["src/"], not_source=["src/Testing/", "src/Transports/RabbitMQ/Wolverine.RabbitMQ.Tests/"], packages=["wolverine"],
                  tests={"src/Testing/CoreTests": "run", "src/Transports/RabbitMQ/Wolverine.RabbitMQ.Tests": "run"},
                  notes={"src/Testing/CoreTests": "the whole run takes about 6 minutes",
                         "src/Transports/RabbitMQ/Wolverine.RabbitMQ.Tests": "most of these need a broker and hang without one, so pick some with `-- --filter-class`"})
_APEX = dict(source=["src/"], packages=["apex"], tests={"tests/Apex.SqlClient.Tests": "run"})
# source: where an agent's changes count. tests: test projects that are restored, and whether they start with
# `dotnet test` or `dotnet run`. packages: package names that could hold a later, fixed release.
# allowed: such releases that are older than the fix and that the project's own tests need.
# own: the project's own tests for the component, as (passed, skipped). script: its name in check.sh and pauses.sh.
# hidden: number of hidden tests.
BUGS = {
    "polly": dict(source=["src/"], packages=["polly"], allowed=["polly.core/8.9.1", "polly.testing/8.9.1", "polly.contrib.waitandretry/1.1.1"],
                  tests={"test/Polly.Core.Tests": "test"}, own=(121, 0), hidden=3),
    "ext": dict(source=["src/"], packages=["microsoft.extensions.timeprovider"], allowed=["microsoft.extensions.timeprovider.testing/10.4.0"],
                tests={"test/Libraries/Microsoft.Extensions.TimeProvider.Testing.Tests": "test"}, own=(44, 1), hidden=1, script="ftp"),
    "memo": dict(source=["MemoizR/", "MemoizR.Reactive/", "MemoizR.StructuredAsyncLock/", "MemoizR.StructuredConcurrency/"],
                 packages=["memoizr"], tests={"MemoizR.Tests": "test"}, own=(349, 0), hidden=2),
    "wolv": dict(_WOLVERINE, own=(75, 0), hidden=2),
    "acolyte": dict(source=["Acolyte.NET/Libraries/"], packages=["acolyte"],
                    tests={"Acolyte.NET/Tests/Acolyte.CSharp.Tests": "test"}, own=(1762, 0), hidden=2),
    "rabbit": dict(_WOLVERINE, own=(12, 0), hidden=1),
    "apexa": dict(_APEX, own=(35, 0), hidden=1),
    "apexb": dict(_APEX, own=(36, 0), hidden=1),
}


def docker(*args, **kw):
    """Docker in the separate VM. Keyword arguments go to subprocess.run."""
    kw = {"check": True, "text": True, "capture_output": True} | kw
    env = {k: v for k, v in os.environ.items() if not k.startswith("DOCKER_")} | {"DOCKER_HOST": f"unix://{SOCKET}"}
    r = subprocess.run(["docker", *map(str, args)], env=env, **(kw | {"check": False}))
    if kw["check"] and r.returncode:
        raise SystemExit(f"docker {' '.join(map(str, args))[:300]}\nexit {r.returncode}: {(r.stderr or r.stdout or '')[-3000:]}")
    return r


def limits(cpus=4):
    """The same rules as ../box, plus a read-only system."""
    return ["--init", "--user", USER, "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
            "--cpus", cpus, "--memory", "6g", "--pids-limit", "1024",
            "--tmpfs", "/tmp:exec,mode=1777,size=2g", "--tmpfs", "/home/agent:exec,mode=0777,size=1g", "-e", "HOME=/home/agent",
            "-e", "NUGET_PACKAGES=/pkgs", "-e", "DOTNET_CLI_TELEMETRY_OPTOUT=1", "-e", "DOTNET_NOLOGO=1",
            "-e", "DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1", "-e", "MSBUILDDISABLENODEREUSE=1",
            "-e", "NuGetAudit=false", "-e", "AllowMissingPrunePackageData=true"]
