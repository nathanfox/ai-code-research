// Records client operations and checks them against the store's consistency
// guarantees. Shared by the deterministic simulator and the real-thread chaos
// harness.
//
// The checker is deliberately independent of DstKv.Kv (it has its own
// timestamp ordering) so a bug in Kv cannot also hide itself from the checker.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;

namespace DstKv.History;

public enum Kind { Put = 1, Get }

public enum Status
{
    Pending,
    Ok,
    /// <summary>The client gave up waiting. The operation may or may not have taken effect.</summary>
    Indeterminate,
}

/// <summary>Mirrors Kv.TS but is ordered independently.</summary>
public readonly record struct Stamp(ulong Counter, ulong Writer)
{
    internal bool Older(Stamp b) => Counter != b.Counter ? Counter < b.Counter : Writer < b.Writer;
    internal bool IsZero => Counter == 0 && Writer == 0;
    public override string ToString() => $"{Counter}.{Writer:x}";
}

/// <summary>One client operation. Start and End are in the harness's time unit
/// (milliseconds in the simulator, microseconds in the chaos harness).</summary>
public sealed class Op
{
    public ulong Id { get; init; }
    public int Client { get; init; }
    public Kind Kind { get; init; }
    public string Key { get; init; } = "";
    public string Value { get; internal set; } = ""; // written (put) or returned (get)
    public long Start { get; init; }
    public long End { get; internal set; }
    public Status Status { get; internal set; }
    public Stamp TS { get; internal set; }

    internal Op Copy() => (Op)MemberwiseClone();

    public override string ToString()
    {
        var status = Status switch { Status.Ok => "ok", Status.Indeterminate => "timeout", _ => "pending" };
        var kind = Kind == Kind.Put ? "put" : "get";
        return $"op#{Id} client={Client} {kind}({Key})=\"{Value}\" ts={TS} [{Start}..{End}] {status}";
    }
}

public sealed record Stats(int Total, int Ok, int Indeterminate);

public sealed record Violation(string Invariant, string Detail, IReadOnlyList<Op> Ops)
{
    public override string ToString()
    {
        var b = new StringBuilder($"{Invariant}: {Detail}");
        foreach (var op in Ops)
        {
            b.Append("\n    ").Append(op);
        }
        return b.ToString();
    }
}

/// <summary>Thread-safe operation history.</summary>
public sealed class OpHistory
{
    private readonly object _gate = new();
    private readonly List<Op> _ops = new();

    public Op Begin(int client, Kind kind, string key, string value, long start)
    {
        lock (_gate)
        {
            var op = new Op { Id = (ulong)_ops.Count + 1, Client = client, Kind = kind, Key = key, Value = value, Start = start };
            _ops.Add(op);
            return op;
        }
    }

    /// <summary>Marks op as acknowledged. For gets, value is the value returned.</summary>
    public void Complete(Op op, long end, Stamp ts, string value)
    {
        lock (_gate)
        {
            op.End = end;
            op.Status = Status.Ok;
            op.TS = ts;
            if (op.Kind == Kind.Get)
            {
                op.Value = value;
            }
        }
    }

    public void TimeOut(Op op, long end)
    {
        lock (_gate)
        {
            op.End = end;
            op.Status = Status.Indeterminate;
        }
    }

    /// <summary>A snapshot of all operations in issue order.</summary>
    public IReadOnlyList<Op> Ops()
    {
        lock (_gate)
        {
            return _ops.Select(o => o.Copy()).ToList();
        }
    }

    public Stats Stats()
    {
        var ops = Ops();
        return new Stats(ops.Count, ops.Count(o => o.Status == Status.Ok), ops.Count(o => o.Status == Status.Indeterminate));
    }

    /// <summary>
    /// Verifies the history and returns the first violation found, or null.
    ///
    /// Invariants (per key, over acknowledged operations; "A before B" means A
    /// ended before B started in real time):
    ///
    ///   no-stale-read      a get returns a timestamp >= every put acknowledged before it started
    ///   monotonic-reads    a get returns a timestamp >= every get that finished before it started
    ///   write-order        a put that starts after another put was acknowledged gets a larger timestamp
    ///   valid-read         a get returns a value some client actually wrote (or nothing, at timestamp 0)
    ///   unique-timestamp   one timestamp never maps to two different values
    /// </summary>
    public Violation? Check()
    {
        var ops = Ops();
        foreach (var key in ops.Select(o => o.Key).Distinct().OrderBy(k => k, StringComparer.Ordinal))
        {
            var v = CheckKey(ops.Where(o => o.Key == key).ToList());
            if (v != null)
            {
                return v;
            }
        }
        return null;
    }

    private static Violation? CheckKey(List<Op> ops)
    {
        var issued = ops.Where(o => o.Kind == Kind.Put).Select(o => o.Value).ToHashSet();
        var puts = ops.Where(o => o.Status == Status.Ok && o.Kind == Kind.Put).ToList();
        var gets = ops.Where(o => o.Status == Status.Ok && o.Kind == Kind.Get).ToList();

        foreach (var r in gets)
        {
            if (r.TS.IsZero && r.Value == "")
            {
                continue;
            }
            if (r.TS.IsZero || !issued.Contains(r.Value))
            {
                return new Violation("valid-read", "get returned a value no client wrote", new[] { r });
            }
        }

        var seen = new Dictionary<Stamp, Op>();
        foreach (var op in puts.Concat(gets))
        {
            if (op.TS.IsZero)
            {
                continue;
            }
            if (seen.TryGetValue(op.TS, out var prev) && prev.Value != op.Value)
            {
                return new Violation("unique-timestamp", $"two different values share timestamp {op.TS}", new[] { prev, op });
            }
            seen[op.TS] = op;
        }

        foreach (var r in gets)
        {
            foreach (var w in puts)
            {
                if (w.End < r.Start && r.TS.Older(w.TS))
                {
                    return new Violation("no-stale-read", "get missed a put that was acknowledged before it started", new[] { w, r });
                }
            }
        }

        foreach (var r2 in gets)
        {
            foreach (var r1 in gets)
            {
                if (r1.End < r2.Start && r2.TS.Older(r1.TS))
                {
                    return new Violation("monotonic-reads", "get returned an older value than an earlier get", new[] { r1, r2 });
                }
            }
        }

        foreach (var w2 in puts)
        {
            foreach (var w1 in puts)
            {
                if (w1.End < w2.Start && !w1.TS.Older(w2.TS))
                {
                    return new Violation("write-order", "later put did not get a larger timestamp", new[] { w1, w2 });
                }
            }
        }
        return null;
    }
}
