// A deterministic simulator for DstKv.Kv.
//
// It runs a whole cluster (nodes, clients, network, disks) on a single thread
// with a virtual clock. Every source of nondeterminism (message delay, drops,
// duplicates, partitions, crashes, disk write-back, the random numbers nodes
// ask for) comes from one seeded generator, so a seed reproduces a run exactly.

using System;
using System.Collections.Generic;
using System.Text;
using DstKv.History;
using DstKv.Kv;

namespace DstKv.Sim;

/// <summary>Workload and fault settings. All times are virtual milliseconds.</summary>
public sealed record SimConfig
{
    public int Nodes { get; init; } = 3;
    public int Clients { get; init; } = 5;
    public IReadOnlyList<string> Keys { get; init; } = new[] { "x", "y" };
    /// <summary>Clients start new operations until this time.</summary>
    public long DurationMs { get; init; } = 5000;

    public long ClientTimeoutMs { get; init; } = 300;
    /// <summary>Pause between a client's operations.</summary>
    public long MaxThinkMs { get; init; } = 20;

    public long MinDelayMs { get; init; } = 1;
    public long MaxDelayMs { get; init; } = 30;
    public double DropProb { get; init; } = 0.05;
    /// <summary>Per node-to-node message.</summary>
    public double DupProb { get; init; } = 0.05;

    /// <summary>Time between a restart and the next crash.</summary>
    public (long Min, long Max) CrashGapMs { get; init; } = (100, 600);
    /// <summary>How long a crashed node stays down.</summary>
    public (long Min, long Max) DownMs { get; init; } = (20, 300);
    public (long Min, long Max) PartitionGapMs { get; init; } = (400, 1500);
    /// <summary>How long one node stays isolated.</summary>
    public (long Min, long Max) PartitionMs { get; init; } = (100, 800);

    /// <summary>Max time before an unsynced disk write is written back.</summary>
    public long FlushMaxMs { get; init; } = 300;

    /// <summary>Trace lines kept for reports (0 = keep all).</summary>
    public int TraceLimit { get; init; } = 400;
}

/// <summary>The outcome of one simulated run.</summary>
public sealed record SimResult(
    ulong Seed,
    Violation? Violation,
    Stats Stats,
    int Events,
    long EndMs,
    ulong TraceHash,
    IReadOnlyList<string> Trace);

public sealed class Simulator
{
    public const int ClientBase = 1000;

    /// <summary>Simulates one cluster with the given seed and checks the history.</summary>
    public static SimResult Run(ulong seed, SimConfig config)
    {
        var s = new Simulator(seed, config);
        s.Loop();
        var v = s._history.Check();
        if (v != null)
        {
            s.Trace($"VIOLATION {v}");
        }
        return new SimResult(seed, v, s._history.Stats(), s._events, s.Now, s._hash, s.TraceLines());
    }

    internal readonly SimConfig Config;
    internal readonly Rng Rng;
    internal long Now;

    private readonly PriorityQueue<Action, (long At, ulong Seq)> _queue = new();
    private ulong _seq;
    private int _events;
    private readonly List<NodeState> _nodes = new();
    private readonly List<int> _peers = new();
    private readonly List<SimClient> _clients = new();
    private readonly OpHistory _history = new();
    private int _isolated = -1;

    private ulong _hash = 0xcbf29ce484222325UL;
    private readonly List<string> _trace = new();
    private int _head;

    private Simulator(ulong seed, SimConfig config)
    {
        Config = config;
        Rng = new Rng(seed);
        for (var i = 0; i < config.Nodes; i++)
        {
            _peers.Add(i);
        }
        for (var i = 0; i < config.Nodes; i++)
        {
            var ns = new NodeState(i, new SimDisk(this));
            _nodes.Add(ns);
            StartNode(ns);
        }
        for (var i = 0; i < config.Clients; i++)
        {
            var c = new SimClient(this, i);
            _clients.Add(c);
            After(Rng.Range(0, config.MaxThinkMs), c.Start);
        }
        After(Rng.Range(config.CrashGapMs.Min, config.CrashGapMs.Max), CrashRandomNode);
        After(Rng.Range(config.PartitionGapMs.Min, config.PartitionGapMs.Max), StartPartition);
    }

    private void Loop()
    {
        const int maxEvents = 5_000_000;
        while (_queue.TryDequeue(out var fn, out var key) && _events < maxEvents)
        {
            Now = key.At;
            _events++;
            fn();
        }
        if (_events >= maxEvents)
        {
            Trace("event limit reached");
        }
    }

    internal void After(long delay, Action fn) => _queue.Enqueue(fn, (Now + delay, ++_seq));

    internal void Trace(string text)
    {
        var line = $"[{Now,6}] {text}";
        foreach (var b in Encoding.UTF8.GetBytes(line + "\n"))
        {
            unchecked
            {
                _hash = (_hash ^ b) * 0x100000001b3UL;
            }
        }
        var limit = Config.TraceLimit;
        if (limit <= 0 || _trace.Count < limit)
        {
            _trace.Add(line);
            return;
        }
        _trace[_head] = line;
        _head = (_head + 1) % limit;
    }

    private List<string> TraceLines()
    {
        var lines = new List<string>(_trace.Count);
        lines.AddRange(_trace.GetRange(_head, _trace.Count - _head));
        lines.AddRange(_trace.GetRange(0, _head));
        return lines;
    }

    internal OpHistory History => _history;

    // ---- nodes and faults ----

    private sealed class NodeState
    {
        public readonly int Id;
        public readonly SimDisk Disk;
        public int Incarnation; // bumped on every crash
        public bool Up = true;
        public Node? Node;

        public NodeState(int id, SimDisk disk)
        {
            Id = id;
            Disk = disk;
        }
    }

    private void StartNode(NodeState ns)
    {
        ns.Node = new Node(new SimEnv(this, ns, ns.Incarnation));
        ns.Node.Start();
    }

    private void CrashRandomNode()
    {
        if (Now >= Config.DurationMs)
        {
            return;
        }
        var ns = _nodes[(int)Rng.Next(_nodes.Count)];
        ns.Up = false;
        ns.Incarnation++;
        ns.Node = null;
        var lost = ns.Disk.Crash();
        Trace($"CRASH node {ns.Id} (lost {lost} unsynced disk writes)");
        After(Rng.Range(Config.DownMs.Min, Config.DownMs.Max), () =>
        {
            ns.Up = true;
            StartNode(ns);
            Trace($"RESTART node {ns.Id}");
            After(Rng.Range(Config.CrashGapMs.Min, Config.CrashGapMs.Max), CrashRandomNode);
        });
    }

    private void StartPartition()
    {
        if (Now >= Config.DurationMs)
        {
            return;
        }
        _isolated = (int)Rng.Next(_nodes.Count);
        Trace($"PARTITION isolate node {_isolated}");
        After(Rng.Range(Config.PartitionMs.Min, Config.PartitionMs.Max), () =>
        {
            Trace($"HEAL node {_isolated}");
            _isolated = -1;
            After(Rng.Range(Config.PartitionGapMs.Min, Config.PartitionGapMs.Max), StartPartition);
        });
    }

    // ---- network ----

    private bool IsNode(int addr) => addr >= 0 && addr < _nodes.Count;

    internal void Send(int from, int to, Message m)
    {
        if (from == to)
        {
            // Messages to self are reliable but not instantaneous.
            After(Rng.Range(Config.MinDelayMs, Config.MaxDelayMs), () => Deliver(from, to, m));
            return;
        }
        if (Rng.Chance(Config.DropProb))
        {
            Trace($"drop {from}->{to} {m}");
            return;
        }
        var copies = IsNode(from) && IsNode(to) && Rng.Chance(Config.DupProb) ? 2 : 1;
        for (var i = 0; i < copies; i++)
        {
            After(Rng.Range(Config.MinDelayMs, Config.MaxDelayMs), () => Deliver(from, to, m));
        }
    }

    private void Deliver(int from, int to, Message m)
    {
        if (from != to && _isolated >= 0 && (from == _isolated || to == _isolated))
        {
            Trace($"partitioned {from}->{to} {m}");
            return;
        }
        if (IsNode(to))
        {
            var ns = _nodes[to];
            if (!ns.Up || ns.Node == null)
            {
                Trace($"node {to} down, lost {from}->{to} {m}");
                return;
            }
            Trace($"recv {from}->{to} {m}");
            ns.Node.Handle(from, m);
            return;
        }
        _clients[to - ClientBase].OnReply(m);
    }

    /// <summary>The IEnv for one incarnation of one node.</summary>
    private sealed class SimEnv : IEnv
    {
        private readonly Simulator _s;
        private readonly NodeState _ns;
        private readonly int _incarnation;

        public SimEnv(Simulator s, NodeState ns, int incarnation)
        {
            _s = s;
            _ns = ns;
            _incarnation = incarnation;
        }

        public int Id => _ns.Id;
        public IReadOnlyList<int> Peers => _s._peers;
        public void Send(int to, Message m) => _s.Send(_ns.Id, to, m);
        public long Now => _s.Now;
        public ulong Rand() => _s.Rng.NextUInt64();
        public IDisk Disk => _ns.Disk;
        public void Log(string line) => _s.Trace(line);

        public void SetTimer(long delayMs, TimerTag t) => _s.After(delayMs, () =>
        {
            if (!_ns.Up || _ns.Incarnation != _incarnation || _ns.Node == null)
            {
                return; // timer belonged to a crashed incarnation
            }
            _ns.Node.OnTimer(t);
        });
    }

    // ---- clients ----

    private sealed class SimClient
    {
        private readonly Simulator _s;
        private readonly int _id;
        private int _n;
        private Op? _pending;

        public SimClient(Simulator s, int id)
        {
            _s = s;
            _id = id;
        }

        private int Address => ClientBase + _id;

        public void Start()
        {
            var s = _s;
            if (s.Now >= s.Config.DurationMs)
            {
                return;
            }
            var key = s.Config.Keys[(int)s.Rng.Next(s.Config.Keys.Count)];
            var coord = (int)s.Rng.Next(s._nodes.Count);
            _n++;
            Op op;
            if (s.Rng.Chance(0.5))
            {
                var value = $"c{_id}-{_n}";
                op = s._history.Begin(_id, Kind.Put, key, value, s.Now);
                s.Trace($"client {_id}: put({key}, {value}) via node {coord} [op#{op.Id}]");
                s.Send(Address, coord, new ClientPut(op.Id, key, value));
            }
            else
            {
                op = s._history.Begin(_id, Kind.Get, key, "", s.Now);
                s.Trace($"client {_id}: get({key}) via node {coord} [op#{op.Id}]");
                s.Send(Address, coord, new ClientGet(op.Id, key));
            }
            _pending = op;
            s.After(s.Config.ClientTimeoutMs, () =>
            {
                if (_pending != op)
                {
                    return;
                }
                s._history.TimeOut(op, s.Now);
                s.Trace($"client {_id}: op#{op.Id} timed out");
                _pending = null;
                Next();
            });
        }

        public void OnReply(Message m)
        {
            var s = _s;
            switch (m)
            {
                case ClientPutOk p when _pending != null && _pending.Id == p.OpId:
                    s._history.Complete(_pending, s.Now, new Stamp(p.TS.Counter, p.TS.Writer), "");
                    s.Trace($"client {_id}: op#{p.OpId} put ok ts={p.TS}");
                    break;
                case ClientGetOk g when _pending != null && _pending.Id == g.OpId:
                    s._history.Complete(_pending, s.Now, new Stamp(g.TS.Counter, g.TS.Writer), g.Value);
                    s.Trace($"client {_id}: op#{g.OpId} get ok \"{g.Value}\" ts={g.TS}");
                    break;
                default:
                    return;
            }
            _pending = null;
            Next();
        }

        private void Next() => _s.After(_s.Rng.Range(0, _s.Config.MaxThinkMs), Start);
    }
}
