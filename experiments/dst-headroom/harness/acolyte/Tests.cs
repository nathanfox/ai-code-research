using Acolyte.Collections.Concurrent;
using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;

public static class AcolyteTests
{
    static readonly Action<ConcurrentHashSet<int>, ConcurrentHashSet<int>>[] Operations =
    [
        (x, y) => x.UnionWith(y), (x, y) => x.AddRange(y), (x, y) => x.ExceptWith(y), (x, y) => x.IntersectWith(y),
        (x, y) => x.SymmetricExceptWith(y), (x, y) => x.SetEquals(y), (x, y) => x.Overlaps(y), (x, y) => x.IsSubsetOf(y),
        (x, y) => x.IsSupersetOf(y), (x, y) => x.IsProperSubsetOf(y), (x, y) => x.IsProperSupersetOf(y),
    ];

    // Two sets are combined with each other at the same time. Both operations must finish.
    [Test]
    public static async Task CombineBothWays()
    {
        var a = new ConcurrentHashSet<int>(new[] { 1, 2 });
        var b = new ConcurrentHashSet<int>(new[] { 2, 3 });
        await Task.WhenAll(Task.Run(() => a.UnionWith(b)), Task.Run(() => b.UnionWith(a)));
        Specification.Assert(a.Contains(3) && b.Contains(1), "an element is missing");
    }

    // The same for every other method that takes a second collection, each against itself.
    [Test]
    public static async Task EveryOperationBothWays()
    {
        foreach (var operation in Operations)
        {
            var a = new ConcurrentHashSet<int>(new[] { 1, 2 });
            var b = new ConcurrentHashSet<int>(new[] { 3, 4 }); // same size, no overlap: no method can skip reading the other set
            await Task.WhenAll(Task.Run(() => operation(a, b)), Task.Run(() => operation(b, a)));
        }
    }
}
