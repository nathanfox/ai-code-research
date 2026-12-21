package kv

const (
	// RetransmitMs is how often a coordinator resends to replicas that have
	// not answered the current phase yet.
	RetransmitMs = 40
	// OpDeadlineMs is how long a coordinator works on an operation before
	// giving up. The client will see a timeout.
	OpDeadlineMs = 800
)

type phase int

const (
	phaseQuery phase = iota + 1
	phaseStore
)

// op is an operation this node is coordinating.
type op struct {
	reqID    uint64
	isPut    bool
	client   int
	opID     uint64
	key      string
	value    string
	phase    phase
	acked    map[int]bool // replicas that answered the current phase
	best     record       // newest record seen during the query phase
	write    record       // record being stored during the store phase
	deadline int64
}

// Node is one replica. It is single-threaded: the environment never calls
// Handle or Timer concurrently.
type Node struct {
	env   Env
	store map[string]record
	ops   map[uint64]*op
}

func NewNode(env Env) *Node {
	return &Node{env: env}
}

// Start initializes the node, recovering state from disk after a restart.
func (n *Node) Start() {
	n.store = map[string]record{}
	n.ops = map[uint64]*op{}
	for _, key := range n.env.Disk().Keys() {
		data, ok := n.env.Disk().Read(key)
		if !ok {
			continue
		}
		rec, err := decodeRecord(data)
		if err != nil {
			n.env.Logf("node %d: corrupt record for %q: %v", n.env.ID(), key, err)
			continue
		}
		n.store[key] = rec
	}
}

func (n *Node) quorum() int {
	return len(n.env.Peers())/2 + 1
}

// Handle processes one incoming message.
func (n *Node) Handle(from int, m Message) {
	switch m := m.(type) {
	case ClientPut:
		n.begin(from, m.OpID, true, m.Key, m.Value)
	case ClientGet:
		n.begin(from, m.OpID, false, m.Key, "")
	case Query:
		rec := n.store[m.Key]
		n.env.Send(from, QueryReply{ReqID: m.ReqID, TS: rec.ts, Value: rec.value})
	case Store:
		n.applyStore(m)
		n.env.Send(from, StoreAck{ReqID: m.ReqID})
	case QueryReply:
		n.onQueryReply(from, m)
	case StoreAck:
		n.onStoreAck(from, m)
	}
}

// Timer drives retransmission and gives up on operations past their deadline.
func (n *Node) Timer(t Timer) {
	o := n.ops[t.ReqID]
	if o == nil {
		return
	}
	if n.env.Now() >= o.deadline {
		n.env.Logf("node %d: abandoning req %x (client %d op %d)", n.env.ID(), o.reqID, o.client, o.opID)
		delete(n.ops, o.reqID)
		return
	}
	n.broadcast(o)
	n.env.SetTimer(RetransmitMs, Timer{ReqID: o.reqID})
}

// applyStore persists a replicated write if it is newer than what we have.
func (n *Node) applyStore(m Store) {
	cur := n.store[m.Key]
	if !cur.ts.Less(m.TS) {
		return
	}
	rec := record{ts: m.TS, value: m.Value}
	n.env.Disk().Write(m.Key, encodeRecord(rec))
	n.env.Disk().Sync()
	n.store[m.Key] = rec
}

func (n *Node) begin(client int, opID uint64, isPut bool, key, value string) {
	o := &op{
		reqID:    n.env.Rand(),
		isPut:    isPut,
		client:   client,
		opID:     opID,
		key:      key,
		value:    value,
		phase:    phaseQuery,
		acked:    map[int]bool{},
		deadline: n.env.Now() + OpDeadlineMs,
	}
	n.ops[o.reqID] = o
	n.broadcast(o)
	n.env.SetTimer(RetransmitMs, Timer{ReqID: o.reqID})
}

// broadcast sends the current phase's request to every replica that has not
// answered it yet.
func (n *Node) broadcast(o *op) {
	for _, p := range n.env.Peers() {
		if o.acked[p] {
			continue
		}
		if o.phase == phaseQuery {
			n.env.Send(p, Query{ReqID: o.reqID, Key: o.key})
		} else {
			n.env.Send(p, Store{ReqID: o.reqID, Key: o.key, TS: o.write.ts, Value: o.write.value})
		}
	}
}

func (n *Node) onQueryReply(from int, m QueryReply) {
	o := n.ops[m.ReqID]
	if o == nil || o.phase != phaseQuery {
		return
	}
	o.acked[from] = true
	if o.best.ts.Less(m.TS) {
		o.best = record{ts: m.TS, value: m.Value}
	}
	if len(o.acked) < n.quorum() {
		return
	}

	if o.isPut {
		o.write = record{
			ts:    TS{Counter: o.best.ts.Counter + 1, Writer: n.env.Rand()},
			value: o.value,
		}
	} else {
		// Write the newest value back to a majority before answering, so no
		// later Get can observe an older value.
		o.write = o.best
	}
	o.phase = phaseStore
	o.acked = map[int]bool{}
	n.broadcast(o)
}

func (n *Node) onStoreAck(from int, m StoreAck) {
	o := n.ops[m.ReqID]
	if o == nil || o.phase != phaseStore {
		return
	}
	o.acked[from] = true
	if len(o.acked) < n.quorum() {
		return
	}
	n.finish(o)
}

func (n *Node) finish(o *op) {
	delete(n.ops, o.reqID)
	if o.isPut {
		n.env.Send(o.client, ClientPutOK{OpID: o.opID, TS: o.write.ts})
	} else {
		n.env.Send(o.client, ClientGetOK{OpID: o.opID, TS: o.write.ts, Value: o.write.value})
	}
}
