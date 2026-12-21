using System.Collections.Generic;

namespace DstKv.Kv;

/// <summary>
/// One replica. It is single-threaded: the environment never calls Handle or
/// OnTimer concurrently.
/// </summary>
public sealed class Node
{
    /// <summary>How often a coordinator resends to replicas that have not answered the current phase.</summary>
    public const long RetransmitMs = 40;

    /// <summary>How long a coordinator works on an operation before giving up. The client sees a timeout.</summary>
    public const long OpDeadlineMs = 800;

    private enum Phase { Query = 1, Store }

    /// <summary>An operation this node is coordinating.</summary>
    private sealed class Op
    {
        public ulong ReqId;
        public bool IsPut;
        public int Client;
        public ulong OpId;
        public string Key = "";
        public string Value = "";
        public Phase Phase;
        public HashSet<int> Acked = new(); // replicas that answered the current phase
        public Record Best = Record.Empty;  // newest record seen during the query phase
        public Record Write = Record.Empty; // record being stored during the store phase
        public long Deadline;
    }

    private readonly IEnv _env;
    private Dictionary<string, Record> _store = new();
    private Dictionary<ulong, Op> _ops = new();

    public Node(IEnv env)
    {
        _env = env;
    }

    /// <summary>Initializes the node, recovering state from disk after a restart.</summary>
    public void Start()
    {
        _store = new Dictionary<string, Record>();
        _ops = new Dictionary<ulong, Op>();
        foreach (var key in _env.Disk.Keys())
        {
            if (!_env.Disk.TryRead(key, out var data))
            {
                continue;
            }
            if (!Record.TryDecode(data, out var rec))
            {
                _env.Log($"node {_env.Id}: corrupt record for '{key}'");
                continue;
            }
            _store[key] = rec;
        }
    }

    private int Quorum => _env.Peers.Count / 2 + 1;

    /// <summary>Processes one incoming message.</summary>
    public void Handle(int from, Message m)
    {
        switch (m)
        {
            case ClientPut p:
                Begin(from, p.OpId, isPut: true, p.Key, p.Value);
                break;
            case ClientGet g:
                Begin(from, g.OpId, isPut: false, g.Key, "");
                break;
            case Query q:
                {
                    var rec = _store.GetValueOrDefault(q.Key, Record.Empty);
                    _env.Send(from, new QueryReply(q.ReqId, rec.Ts, rec.Value));
                    break;
                }
            case Store s:
                ApplyStore(s);
                _env.Send(from, new StoreAck(s.ReqId));
                break;
            case QueryReply r:
                OnQueryReply(from, r);
                break;
            case StoreAck a:
                OnStoreAck(from, a);
                break;
        }
    }

    /// <summary>Drives retransmission and gives up on operations past their deadline.</summary>
    public void OnTimer(TimerTag t)
    {
        if (!_ops.TryGetValue(t.ReqId, out var o))
        {
            return;
        }
        if (_env.Now >= o.Deadline)
        {
            _env.Log($"node {_env.Id}: abandoning req {o.ReqId:x} (client {o.Client} op {o.OpId})");
            _ops.Remove(o.ReqId);
            return;
        }
        Broadcast(o);
        _env.SetTimer(RetransmitMs, new TimerTag(o.ReqId));
    }

    /// <summary>Persists a replicated write if it is newer than what we have.</summary>
    private void ApplyStore(Store m)
    {
        var cur = _store.GetValueOrDefault(m.Key, Record.Empty);
        if (!cur.Ts.Less(m.TS))
        {
            return;
        }
        var rec = new Record(m.TS, m.Value);
        _env.Disk.Write(m.Key, rec.Encode());
        _env.Disk.Sync();
        _store[m.Key] = rec;
    }

    private void Begin(int client, ulong opId, bool isPut, string key, string value)
    {
        var o = new Op
        {
            ReqId = _env.Rand(),
            IsPut = isPut,
            Client = client,
            OpId = opId,
            Key = key,
            Value = value,
            Phase = Phase.Query,
            Deadline = _env.Now + OpDeadlineMs,
        };
        _ops[o.ReqId] = o;
        Broadcast(o);
        _env.SetTimer(RetransmitMs, new TimerTag(o.ReqId));
    }

    /// <summary>Sends the current phase's request to every replica that has not answered it yet.</summary>
    private void Broadcast(Op o)
    {
        foreach (var p in _env.Peers)
        {
            if (o.Acked.Contains(p))
            {
                continue;
            }
            if (o.Phase == Phase.Query)
            {
                _env.Send(p, new Query(o.ReqId, o.Key));
            }
            else
            {
                _env.Send(p, new Store(o.ReqId, o.Key, o.Write.Ts, o.Write.Value));
            }
        }
    }

    private void OnQueryReply(int from, QueryReply m)
    {
        if (!_ops.TryGetValue(m.ReqId, out var o) || o.Phase != Phase.Query)
        {
            return;
        }
        o.Acked.Add(from);
        if (o.Best.Ts.Less(m.TS))
        {
            o.Best = new Record(m.TS, m.Value);
        }
        if (o.Acked.Count < Quorum)
        {
            return;
        }

        if (o.IsPut)
        {
            o.Write = new Record(new TS(o.Best.Ts.Counter + 1, _env.Rand()), o.Value);
        }
        else
        {
            // Write the newest value back to a majority before answering, so no
            // later Get can observe an older value.
            o.Write = o.Best;
        }
        o.Phase = Phase.Store;
        o.Acked = new HashSet<int>();
        Broadcast(o);
    }

    private void OnStoreAck(int from, StoreAck m)
    {
        if (!_ops.TryGetValue(m.ReqId, out var o) || o.Phase != Phase.Store)
        {
            return;
        }
        o.Acked.Add(from);
        if (o.Acked.Count < Quorum)
        {
            return;
        }
        Finish(o);
    }

    private void Finish(Op o)
    {
        _ops.Remove(o.ReqId);
        if (o.IsPut)
        {
            _env.Send(o.Client, new ClientPutOk(o.OpId, o.Write.Ts));
        }
        else
        {
            _env.Send(o.Client, new ClientGetOk(o.OpId, o.Write.Ts, o.Write.Value));
        }
    }
}
