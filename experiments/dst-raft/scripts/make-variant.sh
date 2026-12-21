#!/usr/bin/env bash
# Build a self-contained workspace for one trial.
#
#   scripts/make-variant.sh go <clean|R1|R2|R3|R4|R5> <dst|control> <outdir>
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
rsync -a --exclude bin --exclude obj --exclude .vs --exclude TestResults "$src/" "$out/"

if [ "$bug" != clean ]; then
  patch -s -p1 -d "$out" < "$root/bugs/$bug.patch"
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
