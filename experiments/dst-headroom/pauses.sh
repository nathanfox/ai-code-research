# The second half of the grader: the same tests with a pause after every call in the classes around each bug (harness/pauses).
# Run after check.sh and check9.sh, which build and rewrite the assemblies. A fix counts only if every seed passes in both halves.
# EXTRA_CLASSES names classes that a fix has added.
# Usage: ./box fetch <<<'dotnet restore /work/h/pauses -p:HarnessTfm=net10.0' once, then ./box off <<<'JOBS=8 bash /work/pauses.sh'
source /work/lib.sh; t=net10.0; S5="1 1000003 2000003 3000017 4000037"; S10="$S5 5000011 6000011 7000003 8000009 9000011"
[ -n "$NOBUILD" ] || dotnet build h/pauses --no-restore -p:HarnessTfm=$t -v q -o out/pauses > out/b-pauses.log 2>&1 || { tail -8 out/b-pauses.log; exit 1; }
go() { # name built-folder assembly classes test-assembly methods schedules seeds extra-options
  local n=$1 b=$2 a=$3 c=$4 h=$5 ms=$6 i=$7 ss=$8 x=$9 v s m o
  for v in ${VARIANTS:-old bad1 bad2 fix alt}; do o=Paused-$n-$v; rm -rf out/$o; mkdir -p out/$o; cp -r out/$b-$v-$t/rw out/$o/rw
    dotnet out/pauses/Pauses.dll out/$o/rw/$a out/$o/rw/Microsoft.Coyote.dll ${c//,/ } $EXTRA_CLASSES > out/$o/pauses.log 2>&1 || { echo "PAUSES FAILED $n $v" >&2; cat out/$o/pauses.log >&2; kill $$; exit 1; }
    echo "$n $v: $(tail -1 out/$o/pauses.log)" >&2
    for s in $ss; do for m in ${ms//,/ }; do echo "one $o $t $h $m $((i / ${DIV:-1})) $s $x"; done; done; done; }
X="-s delay-bounding -sv 3 --skip-potential-deadlocks --deadlock-timeout 100"
for b in ${ONLY:-polly ftp memo acolyte apexa apexb rabbit wolv}; do case $b in
  polly) go $b PollyHarness Polly.Core.dll CircuitBreakerManualControl PollyHarness.dll IsolateAndCloseAgree,ThreeCommandsAgree,BuildWhileClosing 10000 "$S5";;
  ftp) go $b FtpHarness Microsoft.Extensions.TimeProvider.Testing.dll Timer,FakeTimeProvider,Waiter FtpHarness.dll ChangeAndDispose 10000 "$S5";;
  memo) go $b MemoHarness MemoizR.dll CacheStateCell,SignalHandlR,MemoHandlR,MemoBase MemoHarness.dll CascadeBehindSilentMark,SilentMarkDuringEvaluation 10000 "$S5" "$X";;
  acolyte) go $b AcolyteHarness Acolyte.CSharp.dll ConcurrentHashSet AcolyteHarness.dll CombineBothWays,EveryOperationBothWays 10000 "$S5";;
  apexa) go $b ApexHarnessapexa Apex.SqlClient.dll BoundedOrderedCommandScheduler Apex.SqlClient.Tests.dll DisposeTwiceAtOnce 20000 "$S5";;
  # The gaps in the incomplete fixes are hit about once in 10,000 to 25,000 schedules, hence the larger budget. The strategy matters:
  # "probabilistic -sv 3" finds bad1 in 9 of 10 seeds, but bad2 in none of 400,000 schedules.
  apexb) go $b ApexHarnessapexb Apex.SqlClient.dll BoundedOrderedCommandScheduler Apex.SqlClient.Tests.dll ExecuteWhileDisposing 40000 "$S10" "-s fair-prioritization -sv 5";;
  rabbit) go $b RabbitHarness Wolverine.RabbitMQ.dll DeadLetterQueueListener Wolverine.RabbitMQ.Tests.dll StopTwiceAtOnce 10000 "$S5";;
  wolv) go $b WolverineHarness Wolverine.dll Endpoint,MessageRoutingConvention CoreTests.dll FirstRoutesThroughConventions,ReadWhileConventionsAdd 30000 "$S5" --enable-memory-access-races;;
esac; done > out/pauses-jobs.txt
JOBS=${JOBS:-4} many < out/pauses-jobs.txt
