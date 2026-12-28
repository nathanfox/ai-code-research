// Runs a test from harness/hlcomp/Tests.cs. A failure shows as an unhandled exception or a deadlock.
switch (args[0])
{
    case "CallbackDisposesComposite": await HeadlessCompositeTests.CallbackDisposesComposite(); break;
    default: return 2;
}
return 0;
