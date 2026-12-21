using System;
using DstKv.Sim;
using Xunit;

namespace DstKv.SimTests;

public class SimTests
{
    [Fact]
    public void SameSeedSameRun()
    {
        var config = new SimConfig();
        for (ulong seed = 0; seed < 5; seed++)
        {
            var a = Simulator.Run(seed, config);
            var b = Simulator.Run(seed, config);
            Assert.True(a.TraceHash == b.TraceHash && a.Events == b.Events,
                $"seed {seed} is not deterministic: hash {a.TraceHash:x} vs {b.TraceHash:x}");
        }
        Assert.NotEqual(Simulator.Run(1, config).TraceHash, Simulator.Run(2, config).TraceHash);
    }

    [Fact]
    public void WorkloadMakesProgress()
    {
        var r = Simulator.Run(7, new SimConfig());
        Assert.True(r.Stats.Ok >= 50, $"only {r.Stats.Ok} operations succeeded; the fault settings are too harsh to be useful");
    }

    /// <summary>Runs DST_SEEDS seeds (default 1000) starting at DST_START.</summary>
    [Fact]
    public void Simulation()
    {
        var seeds = int.Parse(Environment.GetEnvironmentVariable("DST_SEEDS") ?? "1000");
        var start = ulong.Parse(Environment.GetEnvironmentVariable("DST_START") ?? "0");
        var config = new SimConfig();
        for (var i = 0; i < seeds; i++)
        {
            var seed = start + (ulong)i;
            var r = Simulator.Run(seed, config);
            Assert.True(r.Violation == null,
                $"seed {seed}: {r.Violation}\n\nreplay with: dotnet run --project src/DstKv.Dst -- --seed {seed} --trace");
        }
    }
}
