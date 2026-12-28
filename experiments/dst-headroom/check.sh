# Usage: ./box off <<<'bash /work/check.sh'   Optional: VARIANTS="old fix alt bad1 bad2" (after fair.sh) and ONLY="polly ftp memo".
# Seeds are far apart on purpose: neighbouring seeds explore almost the same schedules.
source /work/lib.sh; t=net10.0; SEEDS="1 1000003 2000003 3000017 4000037"
X="-s delay-bounding -sv 3 --skip-potential-deadlocks --deadlock-timeout 100"
L="Nito.Collections.Deque.dll Nito.Disposables.dll Nito.AsyncEx.Tasks.dll Nito.AsyncEx.Coordination.dll MemoizR.StructuredAsyncLock.dll MemoizR.dll MemoHarness.dll"
go() { # folder project configuration methods extra-options assembly...
  local d=$1 n=$2 c=$3 m=$4 x=$5 v s y; shift 5; [ "$x" = - ] && x=
  for v in ${VARIANTS:-old fix}; do local o=$n-$v-$t
    dotnet build h/$d --no-restore -c $c -p:Variant=$v -p:HarnessTfm=$t -v q > out/b-$d.log 2>&1 || { tail -8 out/b-$d.log; exit 1; }
    prep $o $t "$@"
    for s in $SEEDS; do for y in ${m//,/ }; do echo "one $o $t $n.dll $y $((10000 / ${DIV:-1})) $s $x"; done; done | many; done; }
for b in ${ONLY:-polly ftp memo}; do case $b in
  polly) go polly PollyHarness Release IsolateAndCloseAgree,ThreeCommandsAgree,BuildWhileClosing - Polly.Core.dll PollyHarness.dll;;
  ftp) go ftp FtpHarness Release ChangeAndDispose - Microsoft.Extensions.TimeProvider.Testing.dll FtpHarness.dll;;
  # MemoizR must be a Debug build: in Release, Coyote 1.8.0 crashes on ConfigureAwaitOptions.SuppressThrowing, on the fixed code too.
  memo) go memo MemoHarness Debug CascadeBehindSilentMark,SilentMarkDuringEvaluation "$X" $L;;
esac; done
