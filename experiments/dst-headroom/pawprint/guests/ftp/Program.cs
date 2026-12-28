// The same scenario as harness/ftp/Tests.cs. Exit code 1 = a disposed timer fired; the other symptom is an unhandled exception.
using Microsoft.Extensions.Time.Testing;

var time = new FakeTimeProvider();
int fired = 0;
var timer = time.CreateTimer(_ => fired++, null, TimeSpan.FromSeconds(1), Timeout.InfiniteTimeSpan);
await Task.WhenAll(
    Task.Run(() => { timer.Change(TimeSpan.FromSeconds(2), Timeout.InfiniteTimeSpan); }),
    Task.Run(() => timer.Dispose()));
time.Advance(TimeSpan.FromSeconds(10));
if (fired == 0) return 0;
Console.WriteLine("a disposed timer fired");
return 1;
