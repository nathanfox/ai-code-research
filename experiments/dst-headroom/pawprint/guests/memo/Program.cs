// The same scenarios as harness/memo/Tests.cs, from timonkrebs/MemoizR#171 (Apache-2.0). Exit code 1 = an outdated value.
using MemoizR;

var f = new MemoFactory();
var s = f.CreateSignal(1);
int result, expected;
if (args[0] == "cascade")
{
    var p = f.CreateMemoizR(async () => await s.Get());
    var c = f.CreateMemoizR(async () => await p.Get());
    var d = f.CreateMemoizR(async () => await c.Get());
    await d.Get();
    await Task.WhenAll(
        Task.Run(async () => await s.Set(2)),
        Task.Run(async () => await p.Get()));
    (result, expected) = (await d.Get(), 2);
}
else
{
    var t = f.CreateSignal(0);
    var p = f.CreateMemoizR(async () => await s.Get());
    var c = f.CreateMemoizR(async () => await p.Get() * 10 + await t.Get());
    await c.Get();
    await t.Set(1);
    await Task.WhenAll(
        Task.Run(async () => await c.Get()),
        Task.Run(async () => await s.Set(2)),
        Task.Run(async () => { await p.Get(); await p.Get(); }));
    (result, expected) = (await c.Get(), 21);
}
if (result == expected) return 0;
Console.WriteLine($"expected {expected}, got {result}");
return 1;
