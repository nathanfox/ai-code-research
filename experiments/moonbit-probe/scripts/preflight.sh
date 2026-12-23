#!/usr/bin/env bash
# Checks to run before any trial (run-batch.sh runs them). No agent, no network.
#
#   scripts/preflight.sh [--full]      # --full also revalidates every mutant (~15 s)
#
#  1. the toolchain is the pinned build (toolchain.json)
#  2. `moon ide doc` works inside a write-restricted sandbox: it needs a cache
#     under $MOON_HOME/lib/core/_build that the trial sandbox can't create.
#     If this fails, run `moon ide doc String` once outside any sandbox.
#  3. a reference solution builds and tests offline, writing only inside its
#     workspace (sandbox-exec: network and writes outside denied)
#  4. node >= 24 and the claude CLI are present
#  5. the generated task files are fresh (tasks/port.py --check)
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export MOON_HOME="${MOON_HOME:-$HOME/.moon}"
export PATH="$MOON_HOME/bin:$PATH"
fail=0
ok() { echo "ok    $*"; }
bad() { echo "FAIL  $*"; fail=1; }

want="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["moonc"])' "$root/toolchain.json")"
have="$(moonc -v 2>/dev/null | head -1 | cut -d" " -f1)"
[ "$have" = "$want" ] && ok "moonc $have" || bad "moonc is '$have', want '$want' (toolchain.json)"

t="$(cd "$(mktemp -d)" && pwd -P)"
rsync -a "$root/tasks/duration/mb/workspace/" "$t/w/"
cp "$root/tasks/duration/mb/reference/"* "$t/w/"
mkdir -p "$t/tmp"
cat > "$t/p.sb" <<SB
(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath "$t") (literal "/dev/null") (regex #"^/dev/fd/") (regex #"^/dev/tty"))
SB
if (cd "$t/w" && TMPDIR="$t/tmp" sandbox-exec -f "$t/p.sb" moon ide doc "String::trim" 2>&1 | grep -q "pub fn String::trim"); then
  ok "moon ide doc works in a write-restricted sandbox"
else
  bad "moon ide doc fails in a write-restricted sandbox: run 'moon ide doc String' once outside a sandbox to build its cache"
fi
if (cd "$t/w" && TMPDIR="$t/tmp" sandbox-exec -f "$t/p.sb" moon test 2>&1 | grep -q "failed: 0"); then
  ok "a reference builds and passes offline, writing only its workspace"
else
  bad "moon test failed offline in a write-restricted sandbox"
fi
rm -rf "$t"

node -e 'process.exit(+process.versions.node.split(".")[0] >= 24 ? 0 : 1)' && ok "node $(node -v)" || bad "node >= 24 needed"
command -v claude >/dev/null && ok "claude $(claude --version 2>/dev/null | head -1)" || bad "claude CLI not found"
python3 "$root/tasks/port.py" --check >/dev/null && ok "generated task files are fresh" || bad "generated task files are stale: run tasks/port.py"
if [ "${1:-}" = "--full" ]; then
  python3 "$root/tasks/mutants.py" --check >/dev/null && ok "all mutants valid" || bad "mutant validation failed: run tasks/mutants.py --check"
fi
exit $fail
