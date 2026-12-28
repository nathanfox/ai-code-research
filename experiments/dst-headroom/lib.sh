cd /work
coy() { local t=$1; shift; timeout -k 5 "${COY_TIMEOUT:-3600}" dotnet "$(ls -d /work/tools/.store/microsoft.coyote.cli/1.8.0/microsoft.coyote.cli/1.8.0/tools/$t/any)/coyote.dll" "$@"; }
prep() { # name tfm dll... ; rewrites all in ONE run (dependency order), fails loudly
  local o=out/$1 t=$2; shift 2; rm -rf $o/rw $o/res-* $o/log-* $o/rewrite*; cp -r $o/bin $o/rw
  local list; list=$(printf '"%s",' "$@"); echo "{\"AssembliesPath\":\"/work/$o/rw\",\"OutputPath\":\"/work/$o/rw\",\"Assemblies\":[${list%,}]}" > $o/rewrite.coyote.json
  coy $t rewrite $o/rewrite.coyote.json > $o/rewrite.log 2>&1 && ! grep -qiE 'error|would fail' $o/rewrite.log || { echo "REWRITE FAILED $o"; tail -5 $o/rewrite.log; exit 1; }; }
one() { # name tfm harness method iters seed extra...
  local o=out/$1 t=$2 h=$3 m=$4 i=$5 s=$6; shift 6; rm -rf $o/res-$m-$s
  coy $t test $o/rw/$h -m $m -i $i --seed $s --strict --json-report -o $o/res-$m-$s "$@" > $o/log-$m-$s.txt 2>&1; local e=$?
  local r=$(find $o/res-$m-$s -name '*.report.json' | head -1)
  echo "$(basename $o) $m seed=$s exit=$e |$(grep -hE 'verdict:|Explored|Elapsed' $o/log-$m-$s.txt | sed 's/^[. ]*//; s/execution paths*://; s/Exploration verdict: //' | tr '\n' ';') BUG: $(sed -n '/"reports"/,/\]/p' $r | sed -n 2p | cut -c1-150)"; }
# Runs the "one ..." lines on stdin, JOBS at a time. DIV=20 cuts the schedules to a twentieth, for testing the scripts.
export -f coy one; many() { xargs -P "${JOBS:-1}" -d '\n' -I{} bash -c '{}'; }
