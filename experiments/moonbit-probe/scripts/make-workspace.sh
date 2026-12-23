#!/usr/bin/env bash
# Build a self-contained workspace for one trial.
#
#   scripts/make-workspace.sh <task> <arm> <outdir> <oracle.json>
#
# arms: ts | mb-bare | mb-docs (templates/arms.json)
#
# - copies ONLY tasks/<task>/<lang>/workspace/ (spec, stub or buggy code,
#   visible tests, manifest). Held-out cases, references and mutants stay in
#   the repo, which the trial agent can't read.
# - mb-docs only: adds the vendor guide as MOONBIT_GUIDE.md
# - writes TASK.md (templates/render.py)
# - makes one git commit, so there is no history to recover anything from
# - records hashes of the spec, visible tests and manifest in <oracle.json>,
#   which must be outside <outdir>
# - checks, on a scratch copy, that the visible suite runs and fails
# - runs the leak check; fails if it fails
set -euo pipefail

task=${1:?task}; arm=${2:?arm}; out=${3:?outdir}; manifest=${4:?oracle.json}
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
lang="$(python3 "$root/templates/render.py" --lang "$arm")" || exit 2
src="$root/tasks/$task/$lang/workspace"
export MOON_HOME="${MOON_HOME:-$HOME/.moon}"

[ -d "$src" ] || { echo "no such task: $task" >&2; exit 2; }
[ -e "$out" ] && { echo "$out already exists" >&2; exit 2; }
mkdir -p "$out"
out="$(cd "$out" && pwd -P)"
case "$out/" in "$repo"/*) echo "workspace must be outside the repo: $out" >&2; exit 2;; esac
case "$(cd "$(dirname "$manifest")" && pwd -P)/" in "$out"/*) echo "oracle.json must be outside the workspace" >&2; exit 2;; esac

rsync -a "$src/" "$out/"
guide="$(python3 -c 'import json,sys; a=json.load(open(sys.argv[1]))[sys.argv[2]]; print(a.get("guide","") + " " + a.get("guide_as",""))' "$root/templates/arms.json" "$arm")"
read -r guide_src guide_as <<<"$guide"
if [ -n "${guide_src:-}" ]; then cp "$root/$guide_src" "$out/$guide_as"; fi
python3 "$root/templates/render.py" "$task" "$arm" > "$out/TASK.md"

(
  cd "$out"
  git init -q -b main
  git add -A
  git -c user.name=experiment -c user.email=experiment@localhost commit -q -m "initial"
)
python3 "$root/scripts/oracle.py" record "$out" "$manifest" "$lang"

# Sanity, on a scratch copy so no build output lands in the workspace: the
# visible suite compiles and runs, and fails on the shipped code.
scratch="$(mktemp -d)"
rsync -a --exclude .git "$out/" "$scratch/w/"
if [ "$lang" = ts ]; then
  (cd "$scratch/w" && node --test "test/**/*.test.ts" >/dev/null 2>&1) && { echo "make-workspace: visible tests pass on the shipped code" >&2; rm -rf "$scratch"; exit 1; }
else
  set +e
  (cd "$scratch/w" && PATH="$MOON_HOME/bin:$PATH" moon test --frozen > "$scratch/out.txt" 2>&1)
  rc=$?
  set -e
  if [ "$rc" = 0 ] || ! grep -q "^Total tests: [1-9]" "$scratch/out.txt"; then
    echo "make-workspace: the visible suite didn't compile, or passed on the shipped code:" >&2
    tail -5 "$scratch/out.txt" >&2; rm -rf "$scratch"; exit 1
  fi
fi
rm -rf "$scratch"

if ! python3 "$root/scripts/leak_check.py" "$task" "$arm" "$out" > "$out.leak.json"; then
  cat "$out.leak.json" >&2
  echo "make-workspace: leak check failed for $out" >&2
  exit 1
fi
rm -f "$out.leak.json"
echo "$out ($task, $arm) ready"
