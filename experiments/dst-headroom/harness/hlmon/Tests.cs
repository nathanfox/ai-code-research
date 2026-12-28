using Headless.DistributedLocks;
using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Time.Testing;

public static class HeadlessMonitorTests
{
    // The lease is lost while the store hasn't answered yet, and the loss callback disposes the monitor. The callback must return.
    [Test]
    public static async Task CallbackDisposesMonitorDuringProbe()
    {
        var clock = new FakeTimeProvider();
        var handle = new BlockingHandle(clock.GetTimestamp());
        var monitor = new LeaseMonitor(handle, clock, NullLogger.Instance);
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        monitor.LostToken.Register(() =>
        {
            monitor.DisposeAsync().AsTask().GetAwaiter().GetResult();
            done.TrySetResult();
        });
        monitor.TriggerImmediateValidation();
        await handle.Blocking.Task;
        clock.Advance(TimeSpan.FromSeconds(9));
        await done.Task;
        Specification.Assert(monitor.MonitoringTask.IsCompleted, "the monitoring loop is still running");
    }

    sealed class BlockingHandle(long acquired) : LeaseMonitor.ILeaseHandle
    {
        public readonly TaskCompletionSource Blocking = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public string Resource => "r";
        public string LeaseId => "l";
        public TimeSpan LeaseDuration => TimeSpan.FromSeconds(10);
        public TimeSpan MonitoringCadence => TimeSpan.FromSeconds(5);
        public long AcquireTimestamp => acquired;
        public TimeSpan StorageDeadline => TimeSpan.FromSeconds(5);

        public async Task<LeaseMonitor.LeaseState> RenewOrValidateLeaseAsync(CancellationToken cancellationToken)
        {
            var never = new TaskCompletionSource<LeaseMonitor.LeaseState>(TaskCreationOptions.RunContinuationsAsynchronously);
            using var registration = cancellationToken.Register(() => never.TrySetCanceled(cancellationToken));
            Blocking.TrySetResult();
            return await never.Task;
        }
    }
}
