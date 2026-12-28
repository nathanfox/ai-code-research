using Headless.DistributedLocks;
using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Time.Testing;

public static class HeadlessCompositeTests
{
    // One of two leases is lost, and the composite's loss callback disposes the composite. The callback must return.
    [Test]
    public static async Task CallbackDisposesComposite()
    {
        FakeTimeProvider[] clocks = [new(), new()];
        var store = new Store();
        var children = clocks.Select((clock, i) => Child($"r{i}", store, clock)).ToArray();
        var composite = new CompositeDistributedLease(children, "r0+r1", DateTimeOffset.UnixEpoch, TimeSpan.Zero, true, NullLogger.Instance);
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        composite.LostToken.Register(() =>
        {
            composite.DisposeAsync().AsTask().GetAwaiter().GetResult();
            done.TrySetResult();
        });
        clocks[0].Advance(TimeSpan.FromSeconds(9));
        await done.Task;
        Specification.Assert(store.Released == 2, "not every lease was released");
    }

    static IDistributedLease Child(string resource, IDistributedLock store, TimeProvider clock)
    {
        var lease = new DisposableDistributedLock(resource, $"lease-{resource}", null, TimeSpan.FromSeconds(10), TimeSpan.Zero,
            clock.GetTimestamp(), store, true, false, new DistributedLockOptions(), clock, null, NullLogger.Instance);
        lease.AttachMonitor(new LeaseMonitor(lease, clock, NullLogger.Instance));
        return lease;
    }

    // A store that answers a release asynchronously, as a networked store does. Nothing else is expected to be called.
    sealed class Store : IDistributedLock
    {
        public int Released;
        public async Task ReleaseAsync(string resource, string leaseId, CancellationToken cancellationToken) { await Task.Yield(); Interlocked.Increment(ref Released); }

        static NotSupportedException Unexpected() => new("not expected in this test");
        public TimeProvider TimeProvider => TimeProvider.System;
        public Microsoft.Extensions.Logging.ILogger Logger => NullLogger.Instance;
        public TimeSpan DefaultTimeUntilExpires => TimeSpan.FromSeconds(10);
        public TimeSpan DefaultAcquireTimeout => TimeSpan.FromSeconds(10);
        public Task<IDistributedLease> AcquireAsync(string resource, DistributedLockAcquireOptions? options, CancellationToken cancellationToken) => throw Unexpected();
        public Task<IDistributedLease?> TryAcquireAsync(string resource, DistributedLockAcquireOptions? options, CancellationToken cancellationToken) => throw Unexpected();
        public Task<bool> RenewAsync(string resource, string leaseId, TimeSpan? timeUntilExpires, CancellationToken cancellationToken) => throw Unexpected();
        public Task<string?> GetLeaseIdAsync(string resource, CancellationToken cancellationToken) => throw Unexpected();
        public Task<bool> IsLockedAsync(string resource, CancellationToken cancellationToken) => throw Unexpected();
        public Task<TimeSpan?> GetExpirationAsync(string resource, CancellationToken cancellationToken) => throw Unexpected();
        public Task<DistributedLockInfo?> GetLockInfoAsync(string resource, CancellationToken cancellationToken) => throw Unexpected();
        public Task<IReadOnlyList<DistributedLockInfo>> ListActiveLocksAsync(CancellationToken cancellationToken) => throw Unexpected();
        public Task<long> GetActiveLocksCountAsync(CancellationToken cancellationToken) => throw Unexpected();
    }
}
