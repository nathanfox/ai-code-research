#!/usr/bin/env python3
"""Build the workspaces that trial agents start from.

    workspace.py templates [bug ...]   # needs the network, after ../setup.sh and COYOTE_ONLY=1 ../setup9.sh
    workspace.py verify [bug ...]      # the leak check alone

A template is the project before the fix, as one commit without history, with the packages for its tests restored.
Each bug has its own package volume, so an agent sees only what its own project needs. verify() stops if
  - a file differs from the project's old version, apart from the MemoizR files named below
  - there is more than one commit, or an uncommitted change
  - the packages include Coyote or a release of the project itself, unless common.py allows that exact version
"""
import subprocess
import sys

from common import BUGS, SETTLE, TEMPLATES, WORK, docker, limits

# MemoizR ships Coyote tests and a page about them. No arm gets those. Comments that mention Coyote stay.
STRIP = r'''
if [ "$bug" = memo ]; then
  rm -r MemoizR.Tests/CoyoteTests.cs docs/Coyote.md eng/build-coyote-packages.sh .github/workflows/dotnet.yml
  sed -i '/Microsoft\.Coyote/d' Directory.Packages.props
  sed -i '/<!-- The concrete Coyote/,/-->/d; /Microsoft\.Coyote/d' MemoizR.Tests/MemoizR.Tests.csproj
  sed -i '/<!-- Microsoft.Coyote/,/-->/d; /coyote-local" value/d; /<packageSourceMapping>/,/<\/packageSourceMapping>/d' nuget.config
  sed -i '/^The `Microsoft.Coyote\*`/,$d' README.md; echo 'Run the test suite with `dotnet test`.' >> README.md
fi
'''
STRIPPED = {"memo": ["MemoizR.Tests/CoyoteTests.cs", "docs/Coyote.md", "eng/build-coyote-packages.sh", ".github/workflows/dotnet.yml",
                     "Directory.Packages.props", "MemoizR.Tests/MemoizR.Tests.csproj", "nuget.config", "README.md"]}

BUILD = r'''
set -euo pipefail
cd /src/$bug/old; git -c safe.directory=* ls-files -z | tar --null -T - -cf - | tar -xf - -C "$work"; cd "$work"
''' + STRIP + r'''
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=dev GIT_COMMITTER_NAME=dev GIT_AUTHOR_EMAIL=dev@localhost GIT_COMMITTER_EMAIL=dev@localhost
git init -q -b main; git config core.autocrlf false; git add -A -f; git commit -q -m initial
cfg=; [ $bug = polly ] && cfg="--configfile /src/h/polly/restore.config"
# Twice: some packages turn a test project into a program, and only the second restore then fetches its launcher.
for p in $tests; do dotnet restore $p $cfg -v q; dotnet restore $p $cfg -v q --force; done
# What a small console program for net10.0 needs, so that agents can write one with either SDK.
mkdir -p /tmp/app; (cd /tmp/app; echo '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>' > app.csproj; dotnet restore -v q; echo '{}' > global.json; [ ! -f "$work/global.json" ] || cp "$work/global.json" .; dotnet restore -v q --force)
[ -z "$(git status --porcelain)" ] || { git status --short | head; exit 1; }
'''

VERIFY = r'''
set -euo pipefail
cd "$work"; problem() { echo "LEAK: $*"; exit 1; }
[ "$(git rev-list --all | wc -l)" = 1 ] || problem "more than one commit"
[ -z "$(git status --porcelain)$(git stash list)" ] || problem "uncommitted changes: $(git status --porcelain | head -3)"
[ -z "$(git status --porcelain --ignored | grep -vE '/(obj|artifacts)/$|^!! artifacts/$')" ] || problem "ignored files: $(git status --porcelain --ignored | head -5)"
git ls-files -z | sort -z | xargs -0 sha256sum > /tmp/have; (cd /src/$bug/old; git -c safe.directory=* ls-files -z | sort -z | xargs -0 sha256sum) > /tmp/want
diff <(sort /tmp/want) <(sort /tmp/have) | grep '^[<>]' | sed 's/^..[0-9a-f]*  //' | sort -u > /tmp/differ || true
printf '%s\n' $stripped | sort -u | sed '/^$/d' > /tmp/expected; diff /tmp/expected /tmp/differ || problem "differs from the old version"
for n in coyote $packages; do found=$(cd /pkgs; ls -d *"$n"*/*/ 2>/dev/null | sed 's|/$||' | grep -vxF "$(printf '%s\n' $allowed none)" || true); [ -z "$found" ] || problem "package" $found; done
echo "$bug: $(wc -l < /tmp/have) files, $(ls /pkgs | wc -l) packages, differs in $(wc -l < /tmp/differ) files as intended"
'''


def _run(bug, script, network, mounts, **env):
    b = BUGS[bug]
    env = {"bug": bug, "work": str(WORK), "tests": " ".join(b["tests"]), "packages": " ".join(b["packages"]),
           "allowed": " ".join(b.get("allowed", [])), "stripped": " ".join(STRIPPED.get(bug, []))} | env
    return docker("run", "--rm", "-i", "--network", network, *limits(), "-v", "dstwork:/src:ro", *mounts, "-w", "/",
                  *[x for k, v in env.items() for x in ("-e", f"{k}={v}")], "dst-sdk", "bash", "-c", f"sleep {SETTLE}\n{script}")


def volumes(bug):
    return ["-v", f"trial-tpl-{bug}:{WORK}:nocopy", "-v", f"trial-pkgs-{bug}:/pkgs:nocopy"]


def template(bug):
    TEMPLATES.mkdir(parents=True, exist_ok=True)
    for v in (f"trial-tpl-{bug}", f"trial-pkgs-{bug}"):
        docker("volume", "rm", "-f", v)
        docker("volume", "create", v)
    docker("run", "--rm", "--network", "none", *volumes(bug), "dst-sdk", "chown", limits()[2], WORK, "/pkgs")
    _run(bug, BUILD, "fetch", volumes(bug))
    print(_run(bug, VERIFY, "none", volumes(bug)).stdout.strip(), flush=True)
    with open(TEMPLATES / f"{bug}.tar", "wb") as f:
        docker("run", "--rm", "--network", "none", *limits(), *volumes(bug), "-w", WORK, "dst-sdk", "tar", "-cf", "-", ".", stdout=f,
               capture_output=False, text=False)
    docker("volume", "rm", f"trial-tpl-{bug}")


def extract(bug, to):
    to.mkdir(parents=True)
    subprocess.run(["tar", "-xf", TEMPLATES / f"{bug}.tar", "-C", to], check=True)


def verify(bug):
    """The leak check, on the real workspace as the agent's container sees it."""
    return _run(bug, VERIFY, "none", ["-v", f"{WORK}:{WORK}", "-v", f"trial-pkgs-{bug}:/pkgs:ro"]).stdout.strip()


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("templates", "verify"):
        raise SystemExit(__doc__)
    for name in sys.argv[2:] or BUGS:
        if sys.argv[1] == "templates":
            template(name)
        else:
            import shutil
            extract(name, WORK)
            try:
                print(verify(name), flush=True)
            finally:
                shutil.rmtree(WORK.parent)
