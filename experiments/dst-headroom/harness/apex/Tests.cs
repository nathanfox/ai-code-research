using Apex.SqlClient.Internal;
using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;

public static class ApexTests
{
    // apexa (#67): two disposals at once, after a fault. Neither may throw.
    [Test]
    public static async Task DisposeTwiceAtOnce()
    {
        var scheduler = new BoundedOrderedCommandScheduler(1, 4);
        scheduler.Fault(new IOException("fault"));
        await Task.WhenAll(
            Task.Run(async () => await scheduler.DisposeAsync()),
            Task.Run(async () => await scheduler.DisposeAsync()));
        Specification.Assert(scheduler.IsStopped, "not stopped");
    }

    // apexb (#68): one command is in flight and a second is sent while the scheduler is disposed.
    // Both must finish, with a result or an ObjectDisposedException. On the old code the second can be queued after the last drain.
    [Test]
    public static async Task ExecuteWhileDisposing()
    {
        var scheduler = new BoundedOrderedCommandScheduler(4, 4);
        var started = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var active = Finish(scheduler.ExecuteAsync(static _ => ValueTask.CompletedTask, async token =>
        {
            var never = new TaskCompletionSource<int>(TaskCreationOptions.RunContinuationsAsynchronously);
            token.Register(() => never.TrySetCanceled(token)); // not disposed: Dispose spins until the callback ends, and Coyote can't schedule a spin
            started.TrySetResult();
            return await never.Task;
        }));
        await started.Task;
        var second = Task.Run(() => Finish(scheduler.ExecuteAsync(static _ => ValueTask.CompletedTask, static _ => ValueTask.FromResult(42))));
        var dispose = Task.Run(async () => await scheduler.DisposeAsync());
        await Task.WhenAll(active, second, dispose);
        Specification.Assert(await active == -1, "the command in flight was not failed");
    }

    static async Task<int> Finish(ValueTask<int> command)
    {
        try { return await command; }
        catch (ObjectDisposedException) { return -1; }
    }
}
