// Runs DstKv.Kv on real threads, real timers and a real clock, with
// chaos-style fault injection (delays, drops, duplicates, partitions,
// crash/restart). This is the "ordinary integration test" control arm of the
// experiment: same code, same checker, no determinism and no replay.
//
// Disks here behave like a filesystem where every write survives a process
// crash (there is no simulated power loss), which is what most integration
// tests effectively assume.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Threading;
using System.Threading.Channels;
using System.Threading.Tasks;
using DstKv.History;
using DstKv.Kv;

namespace DstKv.RealEnv;

public sealed record ChaosConfig
{
    public int Nodes { get; init; } = 3;
    public int Clients { get; init; } = 5;
    public IReadOnlyList<string> Keys { get; init; } = new[] { "x", "y" };
    public TimeSpan Duration { get; init; } = TimeSpan.FromSeconds(3);
    public TimeSpan ClientTimeout { get; init; } = TimeSpan.FromMilliseconds(300);
    public int MaxThinkMs { get; init; } = 20;
    public int MinDelayMs { get; init; } = 1;
    public int MaxDelayMs { get; init; } = 30;
    public double DropProb { get; init; } = 0.05;
    public double DupProb { get; init; } = 0.05;
    public (int Min, int Max) CrashGapMs { get; init; } = (100, 600);
    public (int Min, int Max) DownMs { get; init; } = (20, 300);
    public (int Min, int Max) PartitionGapMs { get; init; } = (400, 1500);
    public (int Min, int Max) PartitionMs { get; init; } = (100, 800);
}

public sealed class ChaosCluster
{
    public const int ClientBase = 1000;

    /// <summary>Starts a cluster, drives the workload with faults for config.Duration,
    /// and returns the recorded history (times in microseconds).</summary>
    public static async Task<OpHistory> RunAsync(ChaosConfig config)
    {
        var c = new ChaosCluster(config);
        for (var i = 0; i < config.Nodes; i++)
        {
            c.StartNode(i);
        }
        using var cts = new CancellationTokenSource(config.Duration);
        var tasks = c._clients.Select(cl => Task.Run(() => cl.LoopAsync(cts.Token))).ToList();
        tasks.Add(Task.Run(() => c.CrashLoopAsync(cts.Token)));
        tasks.Add(Task.Run(() => c.PartitionLoopAsync(cts.Token)));
        await Task.WhenAll(tasks);
        for (var i = 0; i < config.Nodes; i++)
        {
            await c.StopNodeAsync(i);
        }
        return c._history;
    }

    private readonly ChaosConfig _config;
    private readonly Stopwatch _clock = Stopwatch.StartNew();
    private readonly OpHistory _history = new();
    private readonly List<int> _peers;
    private readonly MemDisk[] _disks;
    private readonly Incarnation?[] _nodes;
    private readonly List<ChaosClient> _clients = new();
    private readonly object _gate = new();
    private int _isolated = -1;

    private ChaosCluster(ChaosConfig config)
    {
        _config = config;
        _peers = Enumerable.Range(0, config.Nodes).ToList();
        _disks = Enumerable.Range(0, config.Nodes).Select(_ => new MemDisk()).ToArray();
        _nodes = new Incarnation?[config.Nodes];
        for (var i = 0; i < config.Clients; i++)
        {
            _clients.Add(new ChaosClient(this, i));
        }
    }

    private long Micros => _clock.Elapsed.Ticks / 10;
    private static int RandRange(int lo, int hi) => Random.Shared.Next(lo, hi + 1);
    private static bool Chance(double p) => Random.Shared.NextDouble() < p;

    // ---- nodes ----

    private sealed record Item(int From, Message? Msg, TimerTag? Timer);

    private sealed class Incarnation
    {
        public required int Id;
        public readonly Channel<Item> Inbox = Channel.CreateBounded<Item>(new BoundedChannelOptions(4096) { FullMode = BoundedChannelFullMode.DropWrite });
        public readonly CancellationTokenSource Quit = new();
        public Task Loop = Task.CompletedTask;

        public void Post(Item item) => Inbox.Writer.TryWrite(item);
    }

    private void StartNode(int id)
    {
        var inc = new Incarnation { Id = id };
        var node = new Node(new RealEnvImpl(this, inc));
        node.Start();
        inc.Loop = Task.Factory.StartNew(async () =>
        {
            try
            {
                await foreach (var item in inc.Inbox.Reader.ReadAllAsync(inc.Quit.Token))
                {
                    if (item.Timer is { } t)
                    {
                        node.OnTimer(t);
                    }
                    else if (item.Msg != null)
                    {
                        node.Handle(item.From, item.Msg);
                    }
                }
            }
            catch (OperationCanceledException)
            {
            }
        }, TaskCreationOptions.LongRunning).Unwrap();
        lock (_gate)
        {
            _nodes[id] = inc;
        }
    }

    private async Task StopNodeAsync(int id)
    {
        Incarnation? inc;
        lock (_gate)
        {
            inc = _nodes[id];
            _nodes[id] = null;
        }
        if (inc != null)
        {
            inc.Quit.Cancel();
            await inc.Loop;
        }
    }

    // ---- network ----

    private void Send(int from, int to, Message m)
    {
        if (from != to && Chance(_config.DropProb))
        {
            return;
        }
        var copies = from != to && from < ClientBase && to < ClientBase && Chance(_config.DupProb) ? 2 : 1;
        for (var i = 0; i < copies; i++)
        {
            _ = Task.Delay(RandRange(_config.MinDelayMs, _config.MaxDelayMs)).ContinueWith(_ => Deliver(from, to, m), TaskScheduler.Default);
        }
    }

    private void Deliver(int from, int to, Message m)
    {
        int isolated;
        Incarnation? inc = null;
        lock (_gate)
        {
            isolated = _isolated;
            if (to < ClientBase)
            {
                inc = _nodes[to];
            }
        }
        if (from != to && isolated >= 0 && (from == isolated || to == isolated))
        {
            return;
        }
        if (to >= ClientBase)
        {
            _clients[to - ClientBase].Replies.Writer.TryWrite(m);
            return;
        }
        inc?.Post(new Item(from, m, null));
    }

    // ---- faults ----

    private static async Task<bool> SleepAsync(int ms, CancellationToken ct)
    {
        try
        {
            await Task.Delay(ms, ct);
            return true;
        }
        catch (OperationCanceledException)
        {
            return false;
        }
    }

    private async Task CrashLoopAsync(CancellationToken ct)
    {
        while (await SleepAsync(RandRange(_config.CrashGapMs.Min, _config.CrashGapMs.Max), ct))
        {
            var id = Random.Shared.Next(_config.Nodes);
            await StopNodeAsync(id);
            var ok = await SleepAsync(RandRange(_config.DownMs.Min, _config.DownMs.Max), ct);
            StartNode(id);
            if (!ok)
            {
                return;
            }
        }
    }

    private async Task PartitionLoopAsync(CancellationToken ct)
    {
        while (await SleepAsync(RandRange(_config.PartitionGapMs.Min, _config.PartitionGapMs.Max), ct))
        {
            lock (_gate)
            {
                _isolated = Random.Shared.Next(_config.Nodes);
            }
            var ok = await SleepAsync(RandRange(_config.PartitionMs.Min, _config.PartitionMs.Max), ct);
            lock (_gate)
            {
                _isolated = -1;
            }
            if (!ok)
            {
                return;
            }
        }
    }

    // ---- env ----

    private sealed class RealEnvImpl : IEnv
    {
        private readonly ChaosCluster _c;
        private readonly Incarnation _inc;

        public RealEnvImpl(ChaosCluster c, Incarnation inc)
        {
            _c = c;
            _inc = inc;
        }

        public int Id => _inc.Id;
        public IReadOnlyList<int> Peers => _c._peers;
        public void Send(int to, Message m) => _c.Send(_inc.Id, to, m);
        public long Now => (long)_c._clock.Elapsed.TotalMilliseconds;
        public ulong Rand() => (ulong)Random.Shared.NextInt64() ^ ((ulong)Random.Shared.Next() << 63);
        public IDisk Disk => _c._disks[_inc.Id];
        public void Log(string line) { }

        public void SetTimer(long delayMs, TimerTag t)
        {
            var inc = _inc;
            _ = Task.Delay(TimeSpan.FromMilliseconds(delayMs)).ContinueWith(_ => inc.Post(new Item(0, null, t)), TaskScheduler.Default);
        }
    }

    /// <summary>Every write is durable immediately (no power-loss simulation).</summary>
    private sealed class MemDisk : IDisk
    {
        private readonly object _gate = new();
        private readonly Dictionary<string, byte[]> _data = new();

        public void Write(string key, byte[] data)
        {
            lock (_gate)
            {
                _data[key] = (byte[])data.Clone();
            }
        }

        public void Sync() { }

        public bool TryRead(string key, out byte[] data)
        {
            lock (_gate)
            {
                if (_data.TryGetValue(key, out var d))
                {
                    data = (byte[])d.Clone();
                    return true;
                }
                data = Array.Empty<byte>();
                return false;
            }
        }

        public IReadOnlyList<string> Keys()
        {
            lock (_gate)
            {
                return _data.Keys.OrderBy(k => k, StringComparer.Ordinal).ToList();
            }
        }
    }

    // ---- clients ----

    private sealed class ChaosClient
    {
        private readonly ChaosCluster _c;
        private readonly int _id;
        private int _n;
        public readonly Channel<Message> Replies = Channel.CreateUnbounded<Message>();

        public ChaosClient(ChaosCluster c, int id)
        {
            _c = c;
            _id = id;
        }

        public async Task LoopAsync(CancellationToken ct)
        {
            var c = _c;
            while (!ct.IsCancellationRequested)
            {
                var key = c._config.Keys[Random.Shared.Next(c._config.Keys.Count)];
                var coord = Random.Shared.Next(c._config.Nodes);
                _n++;
                Op op;
                if (Random.Shared.Next(2) == 0)
                {
                    var value = $"c{_id}-{_n}";
                    op = c._history.Begin(_id, Kind.Put, key, value, c.Micros);
                    c.Send(ClientBase + _id, coord, new ClientPut(op.Id, key, value));
                }
                else
                {
                    op = c._history.Begin(_id, Kind.Get, key, "", c.Micros);
                    c.Send(ClientBase + _id, coord, new ClientGet(op.Id, key));
                }
                await AwaitReplyAsync(op);
                await SleepAsync(RandRange(0, c._config.MaxThinkMs), ct);
            }
        }

        private async Task AwaitReplyAsync(Op op)
        {
            var c = _c;
            using var timeout = new CancellationTokenSource(c._config.ClientTimeout);
            try
            {
                while (true)
                {
                    var m = await Replies.Reader.ReadAsync(timeout.Token);
                    switch (m)
                    {
                        case ClientPutOk p when p.OpId == op.Id:
                            c._history.Complete(op, c.Micros, new Stamp(p.TS.Counter, p.TS.Writer), "");
                            return;
                        case ClientGetOk g when g.OpId == op.Id:
                            c._history.Complete(op, c.Micros, new Stamp(g.TS.Counter, g.TS.Writer), g.Value);
                            return;
                    }
                }
            }
            catch (OperationCanceledException)
            {
                c._history.TimeOut(op, c.Micros);
            }
        }
    }
}
