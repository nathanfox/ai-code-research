// Both scenarios are taken from MemoizR.Tests/CoyoteTests.cs in timonkrebs/MemoizR#171 (Apache-2.0).
using MemoizR;
using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;

public static class MemoTests
{
    [Test]
    public static async Task CascadeBehindSilentMark()
    {
        var f = new MemoFactory();
        var s = f.CreateSignal(1);
        var p = f.CreateMemoizR(async () => await s.Get());
        var c = f.CreateMemoizR(async () => await p.Get());
        var d = f.CreateMemoizR(async () => await c.Get());
        await d.Get();
        await Task.WhenAll(
            Task.Run(async () => await s.Set(2)),
            Task.Run(async () => await p.Get()));
        var result = await d.Get();
        Specification.Assert(result == 2, $"d expected 2, got {result}");
    }

    [Test]
    public static async Task SilentMarkDuringEvaluation()
    {
        var f = new MemoFactory();
        var s = f.CreateSignal(1);
        var t = f.CreateSignal(0);
        var p = f.CreateMemoizR(async () => await s.Get());
        var c = f.CreateMemoizR(async () => await p.Get() * 10 + await t.Get());
        await c.Get();
        await t.Set(1);
        await Task.WhenAll(
            Task.Run(async () => await c.Get()),
            Task.Run(async () => await s.Set(2)),
            Task.Run(async () => { await p.Get(); await p.Get(); }));
        var result = await c.Get();
        Specification.Assert(result == 21, $"c expected 21, got {result}");
    }
}
