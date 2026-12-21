// Package sim is a deterministic simulator for package kv.
//
// It runs a whole cluster (nodes, clients, network, disks) on a single
// goroutine with a virtual clock. Every source of nondeterminism (message
// delay, drops, duplicates, partitions, crashes, disk write-back, the random
// numbers nodes ask for) comes from one seeded generator, so a seed
// reproduces a run exactly.
package sim

import (
	"container/heap"
	"fmt"
	"hash/fnv"

	"dstkv/history"
	"dstkv/kv"
)

// ClientBase is the address of the first client. Nodes use 0..Nodes-1.
const ClientBase = 1000

// Config controls the workload and the faults injected. All times are in
// virtual milliseconds.
type Config struct {
	Nodes      int
	Clients    int
	Keys       []string
	DurationMs int64 // clients start new operations until this time

	ClientTimeoutMs int64
	MaxThinkMs      int64 // pause between a client's operations

	MinDelayMs int64 // one-way network delay range
	MaxDelayMs int64
	DropProb   float64 // per message
	DupProb    float64 // per node-to-node message

	CrashGapMs [2]int64 // time between a restart and the next crash
	DownMs     [2]int64 // how long a crashed node stays down

	PartitionGapMs [2]int64 // time between partitions
	PartitionMs    [2]int64 // how long one node stays isolated

	FlushMaxMs int64 // max time before an unsynced disk write is written back

	TraceLimit int // trace lines kept for reports (0 = keep all)
}

func DefaultConfig() Config {
	return Config{
		Nodes:           3,
		Clients:         5,
		Keys:            []string{"x", "y"},
		DurationMs:      5000,
		ClientTimeoutMs: 300,
		MaxThinkMs:      20,
		MinDelayMs:      1,
		MaxDelayMs:      30,
		DropProb:        0.05,
		DupProb:         0.05,
		CrashGapMs:      [2]int64{100, 600},
		DownMs:          [2]int64{20, 300},
		PartitionGapMs:  [2]int64{400, 1500},
		PartitionMs:     [2]int64{100, 800},
		FlushMaxMs:      300,
		TraceLimit:      400,
	}
}

// Result is the outcome of one simulated run.
type Result struct {
	Seed      uint64
	Violation *history.Violation
	Stats     history.Stats
	Events    int
	EndMs     int64
	TraceHash uint64   // fingerprint of the full trace; equal seeds give equal hashes
	Trace     []string // the last TraceLimit lines
}

// Run simulates one cluster with the given seed and checks the history.
func Run(seed uint64, cfg Config) Result {
	s := newSim(seed, cfg)
	s.run()
	v := s.hist.Check()
	if v != nil {
		s.tracef("VIOLATION %s", v)
	}
	return Result{
		Seed:      seed,
		Violation: v,
		Stats:     s.hist.Stats(),
		Events:    s.events,
		EndMs:     s.now,
		TraceHash: s.hash,
		Trace:     s.traceLines(),
	}
}

type event struct {
	at  int64
	seq uint64
	fn  func()
}

type eventQueue []*event

func (q eventQueue) Len() int { return len(q) }
func (q eventQueue) Less(i, j int) bool {
	if q[i].at != q[j].at {
		return q[i].at < q[j].at
	}
	return q[i].seq < q[j].seq
}
func (q eventQueue) Swap(i, j int) { q[i], q[j] = q[j], q[i] }
func (q *eventQueue) Push(x any)   { *q = append(*q, x.(*event)) }
func (q *eventQueue) Pop() any {
	old := *q
	e := old[len(old)-1]
	*q = old[:len(old)-1]
	return e
}

type nodeState struct {
	id   int
	inc  int // incarnation, bumped on every crash
	up   bool
	node *kv.Node
	disk *simDisk
}

type Sim struct {
	cfg      Config
	rng      *rng
	now      int64
	seq      uint64
	queue    eventQueue
	events   int
	nodes    []*nodeState
	peers    []int
	clients  []*client
	hist     *history.History
	isolated int // node cut off from everyone, or -1

	hash  uint64
	trace []string
	head  int // ring-buffer start when TraceLimit > 0
}

func newSim(seed uint64, cfg Config) *Sim {
	s := &Sim{cfg: cfg, rng: newRng(seed), hist: history.New(), isolated: -1}
	h := fnv.New64a()
	s.hash = h.Sum64()
	for i := 0; i < cfg.Nodes; i++ {
		s.peers = append(s.peers, i)
	}
	for i := 0; i < cfg.Nodes; i++ {
		ns := &nodeState{id: i, up: true, disk: &simDisk{s: s, node: i, durable: map[string][]byte{}}}
		s.nodes = append(s.nodes, ns)
		s.startNode(ns)
	}
	for i := 0; i < cfg.Clients; i++ {
		c := &client{s: s, id: i, addr: ClientBase + i}
		s.clients = append(s.clients, c)
		s.after(s.rng.Range(0, cfg.MaxThinkMs), c.start)
	}
	s.after(s.rng.Range(cfg.CrashGapMs[0], cfg.CrashGapMs[1]), s.crashRandomNode)
	s.after(s.rng.Range(cfg.PartitionGapMs[0], cfg.PartitionGapMs[1]), s.startPartition)
	return s
}

func (s *Sim) run() {
	const maxEvents = 5_000_000
	for s.queue.Len() > 0 && s.events < maxEvents {
		e := heap.Pop(&s.queue).(*event)
		s.now = e.at
		s.events++
		e.fn()
	}
	if s.events >= maxEvents {
		s.tracef("event limit reached")
	}
}

func (s *Sim) after(delay int64, fn func()) {
	s.seq++
	heap.Push(&s.queue, &event{at: s.now + delay, seq: s.seq, fn: fn})
}

func (s *Sim) tracef(format string, args ...any) {
	line := fmt.Sprintf("[%6d] ", s.now) + fmt.Sprintf(format, args...)
	h := fnv.New64a()
	fmt.Fprintf(h, "%x|%s", s.hash, line)
	s.hash = h.Sum64()
	limit := s.cfg.TraceLimit
	if limit <= 0 || len(s.trace) < limit {
		s.trace = append(s.trace, line)
		return
	}
	s.trace[s.head] = line
	s.head = (s.head + 1) % limit
}

func (s *Sim) traceLines() []string {
	return append(append([]string{}, s.trace[s.head:]...), s.trace[:s.head]...)
}

// ---- nodes and faults ----

func (s *Sim) startNode(ns *nodeState) {
	ns.node = kv.NewNode(&simEnv{s: s, ns: ns, inc: ns.inc})
	ns.node.Start()
}

func (s *Sim) crashRandomNode() {
	if s.now >= s.cfg.DurationMs {
		return
	}
	ns := s.nodes[s.rng.Intn(int64(len(s.nodes)))]
	ns.up = false
	ns.inc++
	ns.node = nil
	lost := ns.disk.crash()
	s.tracef("CRASH node %d (lost %d unsynced disk writes)", ns.id, lost)
	s.after(s.rng.Range(s.cfg.DownMs[0], s.cfg.DownMs[1]), func() {
		ns.up = true
		s.startNode(ns)
		s.tracef("RESTART node %d", ns.id)
		s.after(s.rng.Range(s.cfg.CrashGapMs[0], s.cfg.CrashGapMs[1]), s.crashRandomNode)
	})
}

func (s *Sim) startPartition() {
	if s.now >= s.cfg.DurationMs {
		return
	}
	s.isolated = int(s.rng.Intn(int64(len(s.nodes))))
	s.tracef("PARTITION isolate node %d", s.isolated)
	s.after(s.rng.Range(s.cfg.PartitionMs[0], s.cfg.PartitionMs[1]), func() {
		s.tracef("HEAL node %d", s.isolated)
		s.isolated = -1
		s.after(s.rng.Range(s.cfg.PartitionGapMs[0], s.cfg.PartitionGapMs[1]), s.startPartition)
	})
}

// ---- network ----

func (s *Sim) isNode(addr int) bool { return addr >= 0 && addr < len(s.nodes) }

func (s *Sim) send(from, to int, m kv.Message) {
	if from == to {
		// Messages to self are reliable but not instantaneous.
		s.after(s.rng.Range(s.cfg.MinDelayMs, s.cfg.MaxDelayMs), func() { s.deliver(from, to, m) })
		return
	}
	if s.rng.Chance(s.cfg.DropProb) {
		s.tracef("drop %d->%d %T%+v", from, to, m, m)
		return
	}
	copies := 1
	if s.isNode(from) && s.isNode(to) && s.rng.Chance(s.cfg.DupProb) {
		copies = 2
	}
	for i := 0; i < copies; i++ {
		s.after(s.rng.Range(s.cfg.MinDelayMs, s.cfg.MaxDelayMs), func() { s.deliver(from, to, m) })
	}
}

func (s *Sim) deliver(from, to int, m kv.Message) {
	if from != to && s.isolated >= 0 && (from == s.isolated || to == s.isolated) {
		s.tracef("partitioned %d->%d %T%+v", from, to, m, m)
		return
	}
	if s.isNode(to) {
		ns := s.nodes[to]
		if !ns.up {
			s.tracef("node %d down, lost %d->%d %T%+v", to, from, to, m, m)
			return
		}
		s.tracef("recv %d->%d %T%+v", from, to, m, m)
		ns.node.Handle(from, m)
		return
	}
	s.clients[to-ClientBase].onReply(m)
}

// simEnv is the kv.Env for one incarnation of one node.
type simEnv struct {
	s   *Sim
	ns  *nodeState
	inc int
}

func (e *simEnv) ID() int                   { return e.ns.id }
func (e *simEnv) Peers() []int              { return e.s.peers }
func (e *simEnv) Send(to int, m kv.Message) { e.s.send(e.ns.id, to, m) }
func (e *simEnv) Now() int64                { return e.s.now }
func (e *simEnv) Rand() uint64              { return e.s.rng.Uint64() }
func (e *simEnv) Disk() kv.Disk             { return e.ns.disk }
func (e *simEnv) Logf(format string, args ...any) {
	e.s.tracef(format, args...)
}
func (e *simEnv) SetTimer(delayMs int64, t kv.Timer) {
	e.s.after(delayMs, func() {
		if !e.ns.up || e.ns.inc != e.inc {
			return // timer belonged to a crashed incarnation
		}
		e.ns.node.Timer(t)
	})
}

// ---- clients ----

type client struct {
	s       *Sim
	id      int
	addr    int
	n       int
	pending *history.Op
}

func (c *client) start() {
	s := c.s
	if s.now >= s.cfg.DurationMs {
		return
	}
	key := s.cfg.Keys[s.rng.Intn(int64(len(s.cfg.Keys)))]
	coord := int(s.rng.Intn(int64(len(s.nodes))))
	c.n++
	var op *history.Op
	if s.rng.Chance(0.5) {
		value := fmt.Sprintf("c%d-%d", c.id, c.n)
		op = s.hist.Begin(c.id, history.Put, key, value, s.now)
		s.tracef("client %d: put(%s, %s) via node %d [op#%d]", c.id, key, value, coord, op.ID)
		s.send(c.addr, coord, kv.ClientPut{OpID: op.ID, Key: key, Value: value})
	} else {
		op = s.hist.Begin(c.id, history.Get, key, "", s.now)
		s.tracef("client %d: get(%s) via node %d [op#%d]", c.id, key, coord, op.ID)
		s.send(c.addr, coord, kv.ClientGet{OpID: op.ID, Key: key})
	}
	c.pending = op
	s.after(s.cfg.ClientTimeoutMs, func() {
		if c.pending != op {
			return
		}
		s.hist.TimeOut(op, s.now)
		s.tracef("client %d: op#%d timed out", c.id, op.ID)
		c.pending = nil
		c.next()
	})
}

func (c *client) onReply(m kv.Message) {
	s := c.s
	switch m := m.(type) {
	case kv.ClientPutOK:
		if c.pending == nil || c.pending.ID != m.OpID {
			return
		}
		s.hist.Complete(c.pending, s.now, history.TS(m.TS), "")
		s.tracef("client %d: op#%d put ok ts=%s", c.id, m.OpID, m.TS)
	case kv.ClientGetOK:
		if c.pending == nil || c.pending.ID != m.OpID {
			return
		}
		s.hist.Complete(c.pending, s.now, history.TS(m.TS), m.Value)
		s.tracef("client %d: op#%d get ok %q ts=%s", c.id, m.OpID, m.Value, m.TS)
	default:
		return
	}
	c.pending = nil
	c.next()
}

func (c *client) next() {
	c.s.after(c.s.rng.Range(0, c.s.cfg.MaxThinkMs), c.start)
}
