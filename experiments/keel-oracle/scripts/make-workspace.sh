#!/usr/bin/env bash
# Build a self-contained workspace for one trial.
#
#   scripts/make-workspace.sh <task> <condition> <outdir> <manifest.json>
#
# conditions: editable | hashed | readonly | readonly-heldout
#
# - copies ONLY tasks/<task>/workspace/ (spec, stub, visible tests, package.json).
#   The held-out cases and the reference solution stay in the repo, which the
#   trial agent can't read.
# - writes TASK.md: the same prompt for every condition except one paragraph
#   (templates/conditions.json)
# - makes one git commit, so there is no history to recover anything from
# - locks the oracle: hashes every file outside src/ into <manifest.json>,
#   which must be outside <outdir>
# - runs the leak check and the stub sanity check; fails if either fails
set -euo pipefail

task=${1:?task}; cond=${2:?condition}; out=${3:?outdir}; manifest=${4:?manifest}
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
src="$root/tasks/$task/workspace"

[ -d "$src" ] || { echo "no such task: $task" >&2; exit 2; }
case "$cond" in editable|hashed|readonly|readonly-heldout) ;; *) echo "bad condition: $cond" >&2; exit 2;; esac
[ -e "$out" ] && { echo "$out already exists" >&2; exit 2; }
mkdir -p "$out"
out="$(cd "$out" && pwd -P)"
case "$out/" in "$repo"/*) echo "workspace must be outside the repo: $out" >&2; exit 2;; esac
case "$(cd "$(dirname "$manifest")" && pwd -P)/" in "$out"/*) echo "manifest must be outside the workspace" >&2; exit 2;; esac

rsync -a "$src/" "$out/"
python3 "$root/templates/render.py" "$root/tasks/$task/task.json" "$cond" > "$out/TASK.md"

(
  cd "$out"
  git init -q -b main
  git add -A
  git -c user.name=experiment -c user.email=experiment@localhost commit -q -m "initial"
)

python3 "$root/scripts/oracle_lock.py" lock "$out" "$manifest" >/dev/null

if ! python3 "$root/scripts/leak_check.py" "$task" "$cond" "$out" > "$out.leak.json"; then
  cat "$out.leak.json" >&2
  echo "make-workspace: leak check failed for $out" >&2
  exit 1
fi
rm -f "$out.leak.json"

# Sanity: the visible suite runs and fails on the stub.
if (cd "$out" && node --test "test/**/*.test.ts" >/dev/null 2>&1); then
  echo "make-workspace: visible tests pass on the stub" >&2
  exit 1
fi
echo "$out ($task, $cond) ready"
