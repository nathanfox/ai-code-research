using System;
using System.Buffers.Binary;
using System.Text;

namespace DstKv.Kv;

/// <summary>
/// A register timestamp. Timestamps are totally ordered by Counter, then Writer.
/// Writer is a random tie-breaker chosen by the coordinator of a Put, so two
/// different Puts never share a timestamp.
/// </summary>
public readonly record struct TS(ulong Counter, ulong Writer)
{
    /// <summary>True if this timestamp is older than <paramref name="b"/>.</summary>
    public bool Less(TS b)
    {
        if (Counter != b.Counter)
        {
            return Counter < b.Counter;
        }
        return Writer < b.Writer;
    }

    public bool IsZero => Counter == 0 && Writer == 0;

    public override string ToString() => $"{Counter}.{Writer:x}";
}

/// <summary>Any message exchanged between clients and nodes.</summary>
public abstract record Message;

// Client <-> coordinator.
public sealed record ClientPut(ulong OpId, string Key, string Value) : Message;
public sealed record ClientGet(ulong OpId, string Key) : Message;
public sealed record ClientPutOk(ulong OpId, TS TS) : Message;
public sealed record ClientGetOk(ulong OpId, TS TS, string Value) : Message;

// Coordinator <-> replica.
public sealed record Query(ulong ReqId, string Key) : Message;
public sealed record QueryReply(ulong ReqId, TS TS, string Value) : Message;
public sealed record Store(ulong ReqId, string Key, TS TS, string Value) : Message;
public sealed record StoreAck(ulong ReqId) : Message;

/// <summary>Identifies a timer set by a node.</summary>
public readonly record struct TimerTag(ulong ReqId);

/// <summary>What a replica stores for one key.</summary>
internal readonly record struct Record(TS Ts, string Value)
{
    public static readonly Record Empty = new(default, "");

    public byte[] Encode()
    {
        var value = Encoding.UTF8.GetBytes(Value);
        var buf = new byte[16 + value.Length];
        BinaryPrimitives.WriteUInt64BigEndian(buf.AsSpan(0, 8), Ts.Counter);
        BinaryPrimitives.WriteUInt64BigEndian(buf.AsSpan(8, 8), Ts.Writer);
        value.CopyTo(buf, 16);
        return buf;
    }

    public static bool TryDecode(byte[] b, out Record record)
    {
        record = Empty;
        if (b.Length < 16)
        {
            return false;
        }
        var ts = new TS(
            BinaryPrimitives.ReadUInt64BigEndian(b.AsSpan(0, 8)),
            BinaryPrimitives.ReadUInt64BigEndian(b.AsSpan(8, 8)));
        record = new Record(ts, Encoding.UTF8.GetString(b, 16, b.Length - 16));
        return true;
    }
}
