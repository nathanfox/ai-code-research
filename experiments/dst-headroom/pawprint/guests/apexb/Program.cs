// Runs a test from harness/apex/Tests.cs. A failure shows as an unhandled exception or a deadlock.
switch (args[0])
{
    case "ExecuteWhileDisposing": await ApexTests.ExecuteWhileDisposing(); break;
    default: return 2;
}
return 0;
