# The projects' own tests on the second correct fixes, in copies (<project>/altown), after fair.sh.
# Usage: ./box fetch <<<'bash /work/ownfair.sh restore', then ./box off <<<'bash /work/ownfair.sh'. V=old runs them on the old code. Optional: ONLY="wolv rabbit".
export AllowMissingPrunePackageData=true; MODE=${1:-run}; V=${V:-alt}
own() { local n=$1 p=$2; shift 2; [[ -z "$ONLY" || " $ONLY " == *" $n "* ]] || return 0; local d=/work/$n/${V}own
  if [ "$MODE" = restore ]; then rm -rf $d; cp -r /work/$n/$V $d; cd $d
    [ $n = memo ] && { cp /work/memo/fix/Directory.Packages.props /work/memo/fix/nuget.config .; mkdir -p packages/coyote; } # Coyote 1.8.0 in place of the project's fork
    dotnet restore $p -p:NuGetAudit=false -v q; return; fi
  cd $d/$p; echo "== $n $V"; dotnet build --no-restore -f net10.0 -v q -clp:ErrorsOnly && "$@" > /work/out/own-$n-$V.txt 2>&1; grep -E 'Passed!|Failed!|total:|succeeded:|failed:|skipped:|^ *(failed|Failed) ' /work/out/own-$n-$V.txt; }
R="dotnet run --no-build -f net10.0 --" T="dotnet test --no-build -f net10.0" A=tests/Apex.SqlClient.Tests S="--filter FullyQualifiedName~BoundedOrderedCommandSchedulerTests"
own polly test/Polly.Core.Tests $T -- --filter-class '*CircuitBreaker*'
own ext test/Libraries/Microsoft.Extensions.TimeProvider.Testing.Tests $T
own memo MemoizR.Tests $T
own acolyte Acolyte.NET/Tests/Acolyte.CSharp.Tests $T
own apexa $A $R $S; own apexb $A $R $S
own wolv src/Testing/CoreTests $R --filter-namespace CoreTests.Runtime.Routing --filter-namespace CoreTests.Runtime.Scheduled
own rabbit src/Transports/RabbitMQ/Wolverine.RabbitMQ.Tests $R --filter-class Wolverine.RabbitMQ.Tests.RabbitMqTransportTests --filter-class Wolverine.RabbitMQ.Tests.RabbitMqListenerConfigurationTests
