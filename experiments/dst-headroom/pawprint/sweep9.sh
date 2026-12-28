# Usage: ./box off <<<'JOBS=6 bash /work/pawprint/sweep9.sh'   (after setup9.sh)
# The second batch of candidates. Same output as sweep.sh, 20 seeds per single-CPU process.
export R=/work/pawprint/runner/bin/Release/net10.0/Runner.dll DOTNET_PROCESSOR_COUNT=1
job() { # variant guest assembly test first count
  local t0=$SECONDS out; out=$(timeout 1200 dotnet $R /work/pout/$2-$1/bin/$3.dll $5 $6 $4 2>&1); local e=$?
  printf '%s\n' "$(echo "== $1 $2 $4 first=$5 count=$6 exit=$e seconds=$((SECONDS-t0))"; echo "$out" | grep -v 'runtime dirs')"; }
export -f job
echo "arch $(uname -m), $(nproc) CPUs, ${JOBS:-4} jobs"
H=Headless.DistributedLocks.Composition.Tests.Unit
while read -r guest asm test n; do for v in old fix; do for i in $(seq 0 $((n/20-1))); do echo "$v $guest $asm $test $((i*20)) 20"; done; done; done <<L | shuf --random-source=<(yes) | xargs -P "${JOBS:-4}" -L1 bash -c 'job "$@"' _
AcolyteGuest AcolyteGuest CombineBothWays 500
ApexaGuest Apex.SqlClient.Tests DisposeTwiceAtOnce 200
ApexbGuest Apex.SqlClient.Tests ExecuteWhileDisposing 500
HlmonGuest $H CallbackDisposesMonitorDuringProbe 200
HlcompGuest $H CallbackDisposesComposite 200
WolvGuest CoreTests FirstRoutesThroughConventions 500
WolvGuest CoreTests FirstNativeScheduledSends 500
GarnetGuest Garnet.test TimeoutWhileScriptEnds 200
L
echo "## done"
