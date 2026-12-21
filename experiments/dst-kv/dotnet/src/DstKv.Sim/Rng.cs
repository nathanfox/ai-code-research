namespace DstKv.Sim;

/// <summary>
/// SplitMix64. Implemented here rather than using System.Random so the
/// sequence for a seed never changes across .NET versions and matches the Go
/// simulator's generator.
/// </summary>
internal sealed class Rng
{
    private ulong _state;

    public Rng(ulong seed)
    {
        _state = seed;
    }

    public ulong NextUInt64()
    {
        unchecked
        {
            _state += 0x9E3779B97F4A7C15UL;
            var z = _state;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
            return z ^ (z >> 31);
        }
    }

    /// <summary>A value in [0, n).</summary>
    public long Next(long n) => n <= 0 ? 0 : (long)(NextUInt64() % (ulong)n);

    /// <summary>A value in [lo, hi].</summary>
    public long Range(long lo, long hi) => lo + Next(hi - lo + 1);

    /// <summary>True with probability p.</summary>
    public bool Chance(double p) => (NextUInt64() >> 11) / (double)(1UL << 53) < p;
}
