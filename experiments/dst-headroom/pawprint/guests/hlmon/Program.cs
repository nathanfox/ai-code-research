// Runs a test from harness/hlmon/Tests.cs. A failure shows as an unhandled exception or a deadlock.
switch (args[0])
{
    case "CallbackDisposesMonitorDuringProbe": await HeadlessMonitorTests.CallbackDisposesMonitorDuringProbe(); break;
    default: return 2;
}
return 0;
