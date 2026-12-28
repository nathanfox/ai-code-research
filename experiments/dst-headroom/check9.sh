# Usage: ./box off <<<'bash /work/check9.sh'   (after setup9.sh)   Optional: VARIANTS and ONLY, as in check.sh
# The five of the nine other candidates that Coyote can test. For the other four see sweep9.sh.
# 20,000 schedules: at least 10 times the slowest failure on the old code (1,381).
source /work/lib.sh; t=net10.0; SEEDS="1 1000003 2000003 3000017 4000037"; N="${N:-20000}"
go() { # folder project repo test-assembly method extra-options assembly...
  local d=$1 n=$2 r=$3 h=$4 m=$5 x=$6 v s; shift 6; [ "$r" = - ] && r=; [ "$x" = - ] && x=
  for v in ${VARIANTS:-old fix}; do local o=$n$r-$v-$t
    dotnet build h/$d --no-restore -c Debug -p:Repo=$r -p:Variant=$v -p:HarnessTfm=$t -v q > out/b-$n$r.log 2>&1 || { tail -8 out/b-$n$r.log; exit 1; }
    prep $o $t "$@" $h
    for s in $SEEDS; do for y in ${m//,/ }; do echo "one $o $t $h $y $((N / ${DIV:-1})) $s $x"; done; done | many; done; }
for b in ${ONLY:-acolyte apexa apexb rabbit wolv}; do case $b in
  acolyte) go acolyte AcolyteHarness - AcolyteHarness.dll CombineBothWays,EveryOperationBothWays - Acolyte.CSharp.dll;;
  apexa) go apex ApexHarness apexa Apex.SqlClient.Tests.dll DisposeTwiceAtOnce - Apex.SqlClient.dll;;
  apexb) go apex ApexHarness apexb Apex.SqlClient.Tests.dll ExecuteWhileDisposing - Apex.SqlClient.dll;;
  rabbit) go rabbit RabbitHarness - Wolverine.RabbitMQ.Tests.dll StopTwiceAtOnce - Wolverine.dll Wolverine.RabbitMQ.dll;;
  # The race in wolv is between plain field and list accesses, which Coyote only interleaves with this option.
  wolv) go wolv WolverineHarness - CoreTests.dll FirstRoutesThroughConventions,ReadWhileConventionsAdd --enable-memory-access-races Wolverine.dll;;
esac; done
