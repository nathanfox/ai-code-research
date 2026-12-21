using System;
using System.Threading.Tasks;
using DstKv.RealEnv;
using Xunit;
using Xunit.Abstractions;

namespace DstKv.ChaosTests;

public class ChaosTests(ITestOutputHelper output)
{
    /// <summary>
    /// Runs the cluster on real threads with fault injection and checks the
    /// recorded history. Duration: CHAOS_MS (default 3000).
    /// </summary>
    [Fact]
    public async Task Chaos()
    {
        var ms = int.Parse(Environment.GetEnvironmentVariable("CHAOS_MS") ?? "3000");
        var history = await ChaosCluster.RunAsync(new ChaosConfig { Duration = TimeSpan.FromMilliseconds(ms) });
        var st = history.Stats();
        output.WriteLine($"{st.Total} operations, {st.Ok} ok, {st.Indeterminate} timed out");
        Assert.True(st.Ok >= 30, $"only {st.Ok} operations succeeded");
        var v = history.Check();
        Assert.True(v == null, $"consistency violation: {v}");
    }
}
