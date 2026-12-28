# The projects' own tests around each bug, on the old code. Usage: ./box fetch <<<'bash /work/own9.sh restore', then ./box off <<<'bash /work/own9.sh'
# Headless needs IMG=mcr.microsoft.com/dotnet/sdk:10.0 (its pinned SDK 10 finds no prune data in dst-sdk): add the argument "headless".
export AllowMissingPrunePackageData=true
H=tests/Headless.DistributedLocks.Composition.Tests.Unit; A=tests/Apex.SqlClient.Tests; S="--filter FullyQualifiedName~BoundedOrderedCommandSchedulerTests"
own() { local n=$1 p=$2; shift 2; cd /work/$n/${VARIANT:-old}/$p; echo "== $n ${VARIANT:-old}"
  if [ "$MODE" = restore ]; then dotnet restore -p:NuGetAudit=false -v q; return; fi
  dotnet build --no-restore -f net10.0 -v q -clp:ErrorsOnly && "$@" 2>&1 | grep -E 'Passed!|Failed!|total:|succeeded:|failed:|skipped:'; }
R="dotnet run --no-build -f net10.0 --" T="dotnet test --no-build -f net10.0"; MODE=${1:-run}; [ "${2:-}" = headless ] || [ "$1" = headless ] && {
  own hlmon $H $R; own hlcomp $H $R; exit; }
own acolyte Acolyte.NET/Tests/Acolyte.CSharp.Tests $T
own apexa $A $R $S; own apexb $A $R $S
own wolv src/Testing/CoreTests $R --filter-namespace CoreTests.Runtime.Routing --filter-namespace CoreTests.Runtime.Scheduled
own garnet test/standalone/Garnet.test.scripting $T --filter FullyQualifiedName~LuaScriptRunnerTests
# The dead letter listener's own tests need RabbitMQ and PostgreSQL. These classes are the ones that don't.
own rabbit src/Transports/RabbitMQ/Wolverine.RabbitMQ.Tests $R --filter-class Wolverine.RabbitMQ.Tests.RabbitMqTransportTests --filter-class Wolverine.RabbitMQ.Tests.RabbitMqListenerConfigurationTests
