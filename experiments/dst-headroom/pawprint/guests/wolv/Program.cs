// Runs a test from harness/wolv/Tests.cs. A failure shows as an unhandled exception or a deadlock.
switch (args[0])
{
    case "FirstRoutesThroughConventions": await WolverineTests.FirstRoutesThroughConventions(); break;
    case "FirstNativeScheduledSends": await WolverineTests.FirstNativeScheduledSends(); break;
    default: return 2;
}
return 0;
