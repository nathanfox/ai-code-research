#!/usr/bin/env python3
"""The workspaces that trial agents start from. Usage: workspace.py templates | verify

A template is step 0's workspace (3 bugs undone, the tests for all 11 bugs removed) as one commit without history, plus a volume with its
packages. Agents get the packages read-only. verify() stops if there is more than one commit, a changed file, a changelog, or a copy of the
library among the packages that isn't known to be older than the chosen fixes."""
import json
import shutil
import subprocess
import sys

from shared import DATA, IMAGE, LIBS, SETTLE, STEP0, USER, WORK, docker, limits

BUILD = r'''
set -euo pipefail; mkdir /tmp/t; cd /mp/work/$lib/ws; tar -cf - --exclude=./node_modules . | tar -xf - -C /tmp/t; cd /tmp/t
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=dev GIT_COMMITTER_NAME=dev GIT_AUTHOR_EMAIL=dev@localhost GIT_COMMITTER_EMAIL=dev@localhost
git init -q -b main; grep -qx 'node_modules/\?' .gitignore || echo node_modules >> .git/info/exclude; git add -A; git commit -q -m initial; mkdir node_modules; tar -cf - .
'''
VERIFY = r'''
set -euo pipefail; sleep $settle; cd "$work"; problem() { echo "LEAK: $*"; exit 1; }
[ "$(git rev-list --all | wc -l)" = 1 ] || problem "more than one commit"
[ -z "$(git status --porcelain)$(git stash list)" ] || problem "changes: $(git status --porcelain | head -3)"
[ -z "$(find . -path ./node_modules -prune -o -iname 'changelog*' -print | grep -v '^./website' | head -3)" ] || problem "a changelog"
for w in $words; do found=$(grep -rlwF --exclude-dir=node_modules --exclude-dir=.git -e "$w" . | head -3 || true); [ -z "$found" ] || problem "the fix $w is named in" $found; done
for p in $(find node_modules -path "*/$lib/package.json"); do v=$(node -p "require('./$p').version ?? ''"); [ -z "$v" ] || grep -qw -- "$v" <<< "$published" || problem "$p is version $v"; done
[ -z "$(ls -d node_modules/@stryker* 2>/dev/null || true)" ] || problem "Stryker"
echo "$lib: $(git ls-files | wc -l) files, $(ls node_modules | wc -l) package folders"
'''


def template(lib):
    docker("volume", "rm", "-f", f"mp-nm-{lib}")
    docker("volume", "create", f"mp-nm-{lib}")
    docker("run", "--rm", "--network", "none", "-v", "mpwork:/mp:ro", "-v", f"mp-nm-{lib}:/nm:nocopy", IMAGE, "sh", "-c",
           f"cp -a /mp/work/{lib}/ws/node_modules/. /nm/ && rm -rf /nm/.vite /nm/.cache && chown -R {USER} /nm", timeout=900)
    (DATA / "templates").mkdir(exist_ok=True)
    with open(DATA / "templates" / f"{lib}.tar", "wb") as f:
        docker("run", "--rm", "--network", "none", *limits(), "-e", f"lib={lib}", "-v", "mpwork:/mp:ro", IMAGE, "bash", "-c", BUILD, stdout=f, stderr=subprocess.PIPE, capture_output=False, text=False)


def extract(lib, to):
    to.mkdir(parents=True)
    subprocess.run(["tar", "-xf", DATA / "templates" / f"{lib}.tar", "-C", to], check=True)


def mounts(lib):
    return ["-v", f"{WORK}:{WORK}", "-v", f"mp-nm-{lib}:{WORK}/node_modules:ro"]


def verify(lib):
    """on the real workspace, as the agent's container sees it"""
    import re
    words = []
    for b in json.loads((STEP0 / lib / "chosen.json").read_text())["bugs"]:
        words += [b["commit"], *re.findall(r"\(#(\d{3,5})\)", b["title"])]
    env = {"lib": lib, "work": WORK, "settle": SETTLE, "published": " ".join(LIBS[lib]["published"]), "words": " ".join(w if len(w) > 5 else f"#{w}" for w in words)}
    r = docker("run", "--rm", "--network", "none", *limits(), *mounts(lib), *[x for k, v in env.items() for x in ("-e", f"{k}={v}")], "-w", "/", IMAGE, "bash", "-c", VERIFY, check=False)
    if r.returncode:
        raise SystemExit(f"{lib}: {r.stdout[-1500:]}{r.stderr[-1500:]}")
    return r.stdout.strip()


if __name__ == "__main__":
    if sys.argv[1:] not in (["templates"], ["verify"]):
        raise SystemExit(__doc__)
    for name in LIBS:
        if sys.argv[1] == "templates":
            template(name)
        extract(name, WORK)
        try:
            print(verify(name), flush=True)
        finally:
            shutil.rmtree(WORK.parent)
