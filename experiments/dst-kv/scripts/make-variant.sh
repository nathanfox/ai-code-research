#!/usr/bin/env bash
# Build a self-contained workspace for one trial.
#
#   scripts/make-variant.sh <go|dotnet> <clean|B1|B2|B3|B4|B5> <dst|control> <outdir>
#
# - copies the language's code to <outdir>
# - applies the planted bug (bugs/<lang>/<bug>.patch)
# - for the control arm, removes the deterministic simulator (the agent only
#   has the real-concurrency chaos test)
# - keeps only the README blocks for the chosen arm
# - writes TASK.md (identical for both arms; TASK_TEMPLATE=vague for the vague
#   prompt) and makes one git commit, so the
#   agent cannot recover the clean code from history
set -euo pipefail

lang=${1:?lang}; bug=${2:?bug}; arm=${3:?arm}; out=${4:?outdir}
root="$(cd "$(dirname "$0")/.." && pwd)"
src="$root/$lang"

case "$lang" in go|dotnet) ;; *) echo "lang must be go or dotnet" >&2; exit 2;; esac
case "$arm" in dst|control) ;; *) echo "arm must be dst or control" >&2; exit 2;; esac
[ -e "$out" ] && { echo "$out already exists" >&2; exit 2; }

mkdir -p "$out"
rsync -a --exclude bin --exclude obj --exclude .vs --exclude TestResults "$src/" "$out/"

if [ "$bug" != clean ]; then
  patch -s -p1 -d "$out" < "$root/bugs/$lang/$bug.patch"
  # patch keeps a backup (<file>.orig, the unpatched clean code) when a hunk
  # applies at an offset or with fuzz; left in the workspace it hands the
  # agent the answer (it happened in dst-raft pilot 6).
  if [ -n "$(find "$out" -name '*.rej' -print -quit)" ]; then
    echo "make-variant: $bug.patch did not apply cleanly (.rej files in $out)" >&2
    exit 1
  fi
  find "$out" -name '*.orig' -delete
fi

if [ "$arm" = control ]; then
  if [ "$lang" = go ]; then
    rm -rf "$out/sim" "$out/cmd"
  else
    (cd "$out" && dotnet sln DstKv.slnx remove src/DstKv.Sim/DstKv.Sim.csproj src/DstKv.Dst/DstKv.Dst.csproj tests/DstKv.SimTests/DstKv.SimTests.csproj >/dev/null)
    rm -rf "$out/src/DstKv.Sim" "$out/src/DstKv.Dst" "$out/tests/DstKv.SimTests"
  fi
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

# TASK_TEMPLATE=vague selects templates/TASK-vague.md; default is templates/TASK.md.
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
if [ "$lang" = go ]; then
  (cd "$out" && go build ./... )
else
  (cd "$out" && dotnet build DstKv.slnx -v q -nologo >/dev/null)
fi
echo "$out ($lang, $bug, $arm) ready"
