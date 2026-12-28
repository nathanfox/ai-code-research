# Runs in the grading container. grade.py sets b (bug), v (a name for this copy), h (its name in check.sh), DIV, JOBS and EXTRA_CLASSES.
# Exit codes: 10 the patch doesn't apply, 11 the build or the rewriting fails.
cd /work; export ONLY=$h VARIANTS=$v JOBS DIV EXTRA_CLASSES
clean() { rm -rf /work/$b/$v /work/$b/${v}own /work/out/*-$v /work/out/*-$v-*; }
trap clean EXIT; clean
echo "## patch"; cp -r $b/old $b/$v; git -C $b/$v apply --whitespace=nowarn /work/grade.patch || exit 10
echo "## restore"
case $b in polly) p=polly x="--configfile h/polly/restore.config";; ext) p=ftp x=;; apex*) p=apex x="-p:Repo=$b";; *) p=$b x=;; esac
dotnet restore h/$p $x -p:Variant=$v -p:HarnessTfm=net10.0 -p:NuGetAudit=false -v q || exit 11
case $b in polly | ext | memo) s=check.sh;; *) s=check9.sh;; esac
echo "## plain"; bash $s || exit 11
echo "## pauses"; bash pauses.sh 2>&1 || exit 11
echo "## own"; export ONLY=$b V=$v; bash ownfair.sh restore; timeout -k 5 1200 bash ownfair.sh || echo "own tests: exit $?"
echo "## reports"
for f in $(grep -lE '"reports": \[ *$' out/*-$v-net10.0/res-*/*.report.json out/Paused-*-$v/res-*/*.report.json 2>/dev/null | head -4); do echo "-- $f"; sed -n '/"reports"/,/\]/p' $f | cut -c1-6000; done
echo "## end"
