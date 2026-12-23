#!/bin/sh
# Writes the two editions of the Keel-lite spec from the tagged source.
#
#   keel/spec/make-editions.sh [OUTDIR]     (default OUTDIR: keel/spec/build)
#
# Tags in keel-lite-v0.md:
#   - a line containing [LM] or [VO] belongs to that edition only
#   - lines between "<!-- begin X -->" and "<!-- end X -->" belong to X only,
#     where X is LM, VO or SRC (SRC: the combined source only, in neither edition)
# The tag text itself (**[LM]**, (* [LM] *), ...) is removed from the output.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
src="$here/keel-lite-v0.md"
out=${1:-"$here/build"}
mkdir -p "$out"

for ed in VO LM; do
  case $ed in
    VO) name=values-only ;;
    LM) name=local-mutation ;;
  esac
  awk -v ed="$ed" '
    /^<!-- begin (LM|VO|SRC) -->$/ { block = $3; next }
    /^<!-- end (LM|VO|SRC) -->$/   { block = ""; next }
    block != "" && block != ed     { next }
    /\[LM\]/ && ed != "LM"         { next }
    /\[VO\]/ && ed != "VO"         { next }
    {
      gsub(/ *\(\* \[(LM|VO)\] \*\)/, "")
      gsub(/\*\*\[(LM|VO)\]\*\* ?/, "")
      sub(/ +\|$/, " |")
      sub(/ +$/, "")
      print
    }
    END { if (block != "") { print "unclosed block: " block > "/dev/stderr"; exit 1 } }
  ' "$src" > "$out/keel-lite-v0-$name.md"
  echo "wrote $out/keel-lite-v0-$name.md"
done
