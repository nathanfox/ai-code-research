#!/usr/bin/env bash
# Build a self-contained workspace for one trial.
#
#   scripts/make-variant.sh go <clean|R1..R8> <dst|control> <outdir>
#
# SOURCE_REV=<git rev> builds the workspace from that commit's code and bug
# patch instead of the working tree (to rerun an earlier pilot's setup).
#
# - copies the language's code to <outdir>
# - applies the planted bug (bugs/<bug>.patch)
# - for the control arm, removes the deterministic simulator (the agent only
#   has the real-concurrency chaos test)
# - keeps only the README blocks for the chosen arm
# - writes TASK.md (identical for both arms) and makes one git commit, so the
#   agent cannot recover the clean code from history
set -euo pipefail

lang=${1:?lang}; bug=${2:?bug}; arm=${3:?arm}; out=${4:?outdir}
root="$(cd "$(dirname "$0")/.." && pwd)"
src="$root/$lang"

case "$lang" in go) ;; *) echo "lang must be go (this experiment has no .NET port)" >&2; exit 2;; esac
case "$arm" in dst|control) ;; *) echo "arm must be dst or control" >&2; exit 2;; esac
[ -e "$out" ] && { echo "$out already exists" >&2; exit 2; }

mkdir -p "$out"
if [ -n "${SOURCE_REV:-}" ]; then
  prefix="$(git -C "$root" rev-parse --show-prefix)"
  top="$(git -C "$root" rev-parse --show-toplevel)"
  # Run from the top: in a subdirectory, git archive only includes paths under it.
  git -C "$top" archive "$SOURCE_REV:$prefix$lang" | tar -x -C "$out"
  patch_src() { git -C "$root" show "$SOURCE_REV:$(git -C "$root" rev-parse --show-prefix)bugs/$bug.patch"; }
else
  rsync -a --exclude bin --exclude obj --exclude .vs --exclude TestResults "$src/" "$out/"
  patch_src() { cat "$root/bugs/$bug.patch"; }
fi

if [ "$bug" != clean ]; then
  patch_src | patch -s -p1 -d "$out"
  # patch keeps a backup (<file>.orig, the unpatched clean code) when a hunk
  # applies at an offset or with fuzz. Left in the workspace, it hands the
  # agent the answer: in pilot 6 every R1 agent diffed replicate.go.orig.
  if [ -n "$(find "$out" -name '*.rej' -print -quit)" ]; then
    echo "make-variant: $bug.patch did not apply cleanly (.rej files in $out)" >&2
    exit 1
  fi
  find "$out" -name '*.orig' -delete
fi

if [ "$arm" = control ]; then
  rm -rf "$out/sim" "$out/cmd"
fi

# Keep README blocks for this arm: <!-- arm:dst --> ... <!-- /arm:dst -->
python3 -I - "$out/README.md" "$arm" <<'EOF'
import re, sys
path, arm = sys.argv[1], sys.argv[2]
text = open(path).read()
other = "control" if arm == "dst" else "dst"
text = re.sub(r"<!-- arm:%s -->.*?<!-- /arm:%s -->\n?" % (other, other), "", text, flags=re.S)
text = re.sub(r"<!-- /?arm:%s -->\n?" % arm, "", text)
open(path, "w").write(text)
EOF

# TASK_TEMPLATE=<name> selects templates/TASK-<name>.md; default is templates/TASK.md.
template="$root/templates/TASK.md"
[ -n "${TASK_TEMPLATE:-}" ] && template="$root/templates/TASK-${TASK_TEMPLATE}.md"
cp "$template" "$out/TASK.md"

(
  cd "$out"
  git init -q
  git add -A
  git -c user.name=experiment -c user.email=experiment@localhost commit -q -m "initial"
)

# Sanity check: the workspace builds.
(cd "$out" && go build ./...)
echo "$out ($lang, $bug, $arm) ready"
