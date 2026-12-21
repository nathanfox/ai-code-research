// A small replicated key-value store.
//
// Every key is an independent multi-writer atomic register replicated on all
// nodes using a two-phase quorum protocol (in the style of ABD):
//
//   - Put: query a majority for the newest timestamp, pick a larger one,
//     then store (timestamp, value) on a majority.
//   - Get: query a majority for the newest (timestamp, value), write it back
//     to a majority, then answer.
//
// Any node can coordinate any client operation. The intended guarantee is
// linearizability: once a Put is acknowledged, every later Get returns that
// value or a newer one, even when nodes crash and restart and the network
// delays, drops, duplicates and partitions messages.
//
// DETERMINISM RULES (enforced at build time by the DstKv.DetLint analyzer):
// code in this project must not touch time, randomness, threads/tasks, the
// OS or the network directly. Everything goes through IEnv. This is what lets
// the same code run inside the deterministic simulator and on real threads.

using System.Collections.Generic;

namespace DstKv.Kv;

/// <summary>The only way a Node can observe or affect the outside world.</summary>
public interface IEnv
{
    /// <summary>This node's address. Nodes are numbered 0..Peers.Count-1.</summary>
    int Id { get; }

    /// <summary>Addresses of all nodes, including this one.</summary>
    IReadOnlyList<int> Peers { get; }

    /// <summary>Delivers m to <paramref name="to"/> at some point in the future, or never.
    /// Messages may be delayed, dropped, duplicated and reordered.</summary>
    void Send(int to, Message m);

    /// <summary>Calls Node.OnTimer(t) after delayMs milliseconds, unless the node crashes first.</summary>
    void SetTimer(long delayMs, TimerTag t);

    /// <summary>Current time in milliseconds.</summary>
    long Now { get; }

    /// <summary>A random 64-bit number.</summary>
    ulong Rand();

    /// <summary>This node's persistent storage. It survives crashes.</summary>
    IDisk Disk { get; }

    /// <summary>Records a debug line (shown in simulator traces).</summary>
    void Log(string line);
}

/// <summary>Key-value storage with page-cache semantics: Write is buffered and only
/// guaranteed to survive a crash after a subsequent Sync.</summary>
public interface IDisk
{
    void Write(string key, byte[] data);
    void Sync();
    bool TryRead(string key, out byte[] data);
    /// <summary>All stored keys, in ordinal order.</summary>
    IReadOnlyList<string> Keys();
}
