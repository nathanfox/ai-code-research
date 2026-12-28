// Runs a test from harness/acolyte/Tests.cs. A failure shows as an unhandled exception or a deadlock.
switch (args[0])
{
    case "CombineBothWays": await AcolyteTests.CombineBothWays(); break;
    default: return 2;
}
return 0;
