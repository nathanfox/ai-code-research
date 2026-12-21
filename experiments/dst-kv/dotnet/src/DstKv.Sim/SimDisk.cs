using System;
using System.Collections.Generic;
using System.Linq;
using DstKv.Kv;

namespace DstKv.Sim;

/// <summary>
/// A disk behind an OS page cache. Writes land in the cache and reach the
/// durable store either on Sync or after a random write-back delay. A crash
/// throws away whatever is still in the cache.
/// </summary>
internal sealed class SimDisk : IDisk
{
    private readonly Simulator _sim;
    private readonly Dictionary<string, byte[]> _durable = new();
    private readonly List<(ulong Seq, string Key, byte[] Data)> _pending = new();
    private ulong _nextSeq;

    public SimDisk(Simulator sim)
    {
        _sim = sim;
    }

    public void Write(string key, byte[] data)
    {
        var seq = ++_nextSeq;
        _pending.Add((seq, key, (byte[])data.Clone()));
        _sim.After(_sim.Rng.Range(0, _sim.Config.FlushMaxMs), () => FlushThrough(seq));
    }

    public void Sync() => FlushThrough(_nextSeq);

    /// <summary>Makes every pending write with seq &lt;= upTo durable, in order.</summary>
    private void FlushThrough(ulong upTo)
    {
        var i = 0;
        for (; i < _pending.Count && _pending[i].Seq <= upTo; i++)
        {
            _durable[_pending[i].Key] = _pending[i].Data;
        }
        _pending.RemoveRange(0, i);
    }

    public bool TryRead(string key, out byte[] data)
    {
        for (var i = _pending.Count - 1; i >= 0; i--)
        {
            if (_pending[i].Key == key)
            {
                data = (byte[])_pending[i].Data.Clone();
                return true;
            }
        }
        if (_durable.TryGetValue(key, out var d))
        {
            data = (byte[])d.Clone();
            return true;
        }
        data = Array.Empty<byte>();
        return false;
    }

    public IReadOnlyList<string> Keys() =>
        _durable.Keys.Concat(_pending.Select(p => p.Key)).Distinct().OrderBy(k => k, StringComparer.Ordinal).ToList();

    /// <summary>Drops the page cache and reports how many writes were lost.</summary>
    public int Crash()
    {
        var lost = _pending.Count;
        _pending.Clear();
        return lost;
    }
}
