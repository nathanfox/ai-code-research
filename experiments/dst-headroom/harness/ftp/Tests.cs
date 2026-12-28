using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;
using Microsoft.Extensions.Time.Testing;

public static class FtpTests
{
    // Change and Dispose overlap. Once both have returned, the timer is disposed and must never fire,
    // and advancing the clock must not throw.
    [Test]
    public static async Task ChangeAndDispose()
    {
        var time = new FakeTimeProvider();
        int fired = 0;
        var timer = time.CreateTimer(_ => fired++, null, TimeSpan.FromSeconds(1), Timeout.InfiniteTimeSpan);
        var t1 = Task.Run(() => timer.Change(TimeSpan.FromSeconds(2), Timeout.InfiniteTimeSpan));
        var t2 = Task.Run(() => timer.Dispose());
        await Task.WhenAll(t1, t2);
        time.Advance(TimeSpan.FromSeconds(10));
        Specification.Assert(fired == 0, "a disposed timer fired");
    }
}
