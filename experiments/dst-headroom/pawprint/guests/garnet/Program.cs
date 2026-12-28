// Runs a test from harness/garnet/Tests.cs. A failure shows as an unhandled exception or a deadlock.
switch (args[0])
{
    case "TimeoutWhileScriptEnds": await GarnetTests.TimeoutWhileScriptEnds(); break;
    default: return 2;
}
return 0;
