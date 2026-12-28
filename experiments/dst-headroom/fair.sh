# Is the grader fair? Applies fixes/<project>/{alt,bad1,bad2}.patch to copies of the old code and restores them, offline.
# Usage: ./box off <<<'bash /work/fair.sh', then ./box off <<<'export VARIANTS="alt bad1 bad2"; bash /work/check.sh; bash /work/check9.sh'
# alt must pass every test. bad1 and bad2 must fail at least one. wolv and rabbit also have alt2, a third correct fix.
# Optional: ONLY="wolv rabbit".
set -euo pipefail
cd /work
for p in fixes/*/*.patch; do r=$(basename "$(dirname $p)") v=$(basename $p .patch); d=$r/$v
  [[ -z "${ONLY:-}" || " $ONLY " == *" $r "* ]] || continue
  rm -rf $d; cp -r $r/old $d; git -C $d apply --whitespace=nowarn /work/$p; echo "$d: $(git -C $d diff --shortstat)"
  case $r in polly) h=polly x="--configfile h/polly/restore.config";; ext) h=ftp x=;; apex*) h=apex x="-p:Repo=$r";; *) h=$r x=;; esac
  dotnet restore h/$h $x -p:Variant=$v -p:HarnessTfm=net10.0 -p:NuGetAudit=false -v q; done
