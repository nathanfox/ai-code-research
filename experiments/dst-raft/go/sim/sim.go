// Package sim is a deterministic simulator for the replicated key-value
// service.
//
// It runs a whole cluster (servers, clients, network, disks) on a single
// goroutine with a virtual clock. Every source of nondeterminism (message
// delay, drops, duplicates, partitions, crashes, disk write-back, and the
// random numbers servers ask for) comes from one seeded generator, so a seed
// reproduces a run exactly.
package sim

import (
	"container/heap"
	"fmt"
	"hash/fnv"

	"dstraft/api"
	"dstraft/env"
	"dstraft/history"
	"dstraft/server"
)

// ClientBase is the address of the first client. Servers use 0..Servers-1.
const ClientBase = 1000

// Config controls the workload and the faults injected. Times are virtual ms.
type Config struct {
	Servers    int
	Clients    int
	Keys       []string
	DurationMs int64 // clients start new operations until this time

	AttemptTimeoutMs int64 // client resends to another server after this
	OpTimeoutMs      int64 // client gives up on an operation after this
	MaxThinkMs       int64 // pause between a client's operations

	MinDelayMs int64 // one-way network delay range
	MaxDelayMs int64
	DropProb   float64 // per message
	DupProb    float64 // per server-to-server message

	CrashGapMs [2]int64 // time between a restart and the next crash
	DownMs     [2]int64 // how long a crashed server stays down

	PartitionGapMs [2]int64 // time between partitions
	PartitionMs    [2]int64 // how long a partition lasts

	FlushMaxMs int64 // max time before an unsynced disk write is written back

	// LongDelayProb is the chance that a server-to-server message is held
	// for LongDelayMs instead of the usual delay: long enough to outlive a
	// crash and restart of its sender, as a real asynchronous network may.
	LongDelayProb float64
	LongDelayMs   [2]int64

	// Faults aimed at the leader, where they do the most damage: the share
	// of crashes that hit the current leader (if it is up) instead of a
	// random server, and the share of partitions that put it in the
	// minority.
	LeaderCrashProb     float64
	LeaderPartitionProb float64

	// ShiftPartitionProb is the share of partitions that shift: first two
	// followers are cut off from the leader and the other two for
	// ShiftFirstMs, then in one step the cut moves, so the leader is left
	// with the two followers that fell behind while the other two are cut
	// off for ShiftSecondMs.
	ShiftPartitionProb float64
	ShiftFirstMs       [2]int64
	ShiftSecondMs      [2]int64

	// SyncCrashProb is the share of crashes that happen inside the victim's
	// next Disk().Sync instead of between events: the sync stores a random
	// part of the pending writes (in order per key) and the server dies
	// mid-handler. If the victim doesn't sync within SyncCrashWaitMs it
	// crashes normally.
	SyncCrashProb   float64
	SyncCrashWaitMs int64

	// LivenessWindowMs: while a majority of servers is up and connected,
	// some client operation must complete in every window of this length
	// (0 disables the check).
	LivenessWindowMs int64

	TraceLimit int // trace lines kept for reports (0 = keep all)
}

func DefaultConfig() Config {
	return Config{
		Servers:          5,
		Clients:          5,
		Keys:             []string{"x", "y"},
		DurationMs:       10000,
		AttemptTimeoutMs: 250,
		OpTimeoutMs:      2000,
		MaxThinkMs:       20,
		MinDelayMs:       1,
		MaxDelayMs:       20,
		DropProb:         0.03,
		DupProb:          0.03,
		CrashGapMs:       [2]int64{300, 1500},
		DownMs:           [2]int64{50, 600},
		PartitionGapMs:   [2]int64{500, 2000},
		PartitionMs:      [2]int64{200, 3000},
		FlushMaxMs:       300,
		LongDelayProb:    0.05,
		LongDelayMs:      [2]int64{100, 3000},

		LeaderCrashProb:     0.5,
		LeaderPartitionProb: 0.5,
		ShiftPartitionProb:  0.5,
		ShiftFirstMs:        [2]int64{500, 2000},
		ShiftSecondMs:       [2]int64{1000, 8000},
		SyncCrashProb:       0.5,
		SyncCrashWaitMs:     300,
		LivenessWindowMs:    4000,
		TraceLimit:          600,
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
	v := s.run()
	if v == nil {
		v = s.hist.Check()
	}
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

type serverState struct {
	id  int
	inc int // incarnation, bumped on every crash
	up  bool
	srv *server.Server
	// crashInSync: a crash is due and will happen inside this server's next
	// Sync (see Config.SyncCrashProb).
	crashInSync bool
	disk        *simDisk
}

type Sim struct {
	cfg     Config
	rng     *rng
	now     int64
	seq     uint64
	queue   eventQueue
	events  int
	servers []*serverState
	peers   []int
	clients []*client
	hist    *history.History
	side    []int // partition side per server (all 0 = no partition)

	// leader is the server that most recently became leader (of the highest
	// term seen), or -1. It may since have crashed or been deposed.
	leader, leaderTerm int

	hash  uint64
	trace []string
	head  int
}

func newSim(seed uint64, cfg Config) *Sim {
	s := &Sim{cfg: cfg, rng: newRng(seed), hist: history.New(), side: make([]int, cfg.Servers), leader: -1}
	s.hash = fnv.New64a().Sum64()
	for i := 0; i < cfg.Servers; i++ {
		s.peers = append(s.peers, i)
	}
	for i := 0; i < cfg.Servers; i++ {
		ss := &serverState{id: i, up: true, disk: &simDisk{s: s, node: i, durable: map[string][]byte{}}}
		s.servers = append(s.servers, ss)
	}
	for _, ss := range s.servers {
		s.startServer(ss)
	}
	for i := 0; i < cfg.Clients; i++ {
		c := &client{s: s, id: i, addr: ClientBase + i, clientID: uint64(i + 1), target: -1}
		s.clients = append(s.clients, c)
		s.after(s.rng.Range(0, cfg.MaxThinkMs), c.start)
	}
	s.after(s.rng.Range(cfg.CrashGapMs[0], cfg.CrashGapMs[1]), s.crashRandomServer)
	s.after(s.rng.Range(cfg.PartitionGapMs[0], cfg.PartitionGapMs[1]), s.startPartition)
	s.hist.ConfigureLiveness(cfg.LivenessWindowMs, cfg.DurationMs)
	s.updateAvailability()
	return s
}

// updateAvailability tells the checker whether a majority of servers is up
// and on the same side of any partition. Call it after every crash, restart,
// partition and heal.
func (s *Sim) updateAvailability() {
	up := map[int]int{}
	for i, ss := range s.servers {
		if ss.up {
			up[s.side[i]]++
		}
	}
	quorum := len(s.servers)/2 + 1
	s.hist.QuorumAvailable(s.now, up[0] >= quorum || up[1] >= quorum)
}

// run executes events until the queue drains. A panic inside a server is
// reported as a violation rather than crashing the simulator.
func (s *Sim) run() (v *history.Violation) {
	defer func() {
		if p := recover(); p != nil {
			v = &history.Violation{Invariant: "panic", Detail: fmt.Sprint(p)}
		}
	}()
	end := s.cfg.DurationMs + s.cfg.OpTimeoutMs + 1000
	const maxEvents = 10_000_000
	for s.queue.Len() > 0 && s.events < maxEvents {
		e := heap.Pop(&s.queue).(*event)
		if e.at > end {
			break // only heartbeats and elections are left
		}
		s.now = e.at
		s.events++
		s.dispatch(e.fn)
	}
	return nil
}

// crashSignal unwinds a server's handler when it crashes inside Sync.
type crashSignal struct{}

// dispatch runs one event, absorbing the unwind of a crash inside Sync. Any
// other panic propagates to run.
func (s *Sim) dispatch(fn func()) {
	defer func() {
		if p := recover(); p != nil {
			if _, ok := p.(crashSignal); !ok {
				panic(p)
			}
		}
	}()
	fn()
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

// ---- servers and faults ----

func (s *Sim) startServer(ss *serverState) {
	ss.srv = server.New(&simEnv{s: s, ss: ss, inc: ss.inc})
	ss.srv.Start()
}

func (s *Sim) crashRandomServer() {
	if s.now >= s.cfg.DurationMs {
		return
	}
	ss := s.servers[s.rng.Intn(int64(len(s.servers)))]
	if s.rng.Chance(s.cfg.LeaderCrashProb) && s.leader >= 0 && s.servers[s.leader].up {
		ss = s.servers[s.leader]
	}
	if s.rng.Chance(s.cfg.SyncCrashProb) {
		ss.crashInSync = true
		s.after(s.cfg.SyncCrashWaitMs, func() {
			if ss.crashInSync { // it never synced
				ss.crashInSync = false
				s.crash(ss, "")
			}
		})
		return
	}
	s.crash(ss, "")
}

// crashInSync is called from the victim's Disk().Sync: it stores a random
// part of the pending writes, crashes the server and unwinds its handler.
func (s *Sim) crashInSync(ss *serverState) {
	ss.crashInSync = false
	kept, of := ss.disk.tornSync()
	s.crash(ss, fmt.Sprintf(" during sync (%d of %d pending writes stored)", kept, of))
	panic(crashSignal{})
}

func (s *Sim) crash(ss *serverState, how string) {
	ss.up = false
	ss.inc++
	ss.srv = nil
	lost := ss.disk.crash()
	s.tracef("CRASH server %d%s, lost %d unsynced disk writes", ss.id, how, lost)
	s.updateAvailability()
	s.after(s.rng.Range(s.cfg.DownMs[0], s.cfg.DownMs[1]), func() {
		ss.up = true
		s.updateAvailability()
		s.startServer(ss)
		s.tracef("RESTART server %d", ss.id)
		s.after(s.rng.Range(s.cfg.CrashGapMs[0], s.cfg.CrashGapMs[1]), s.crashRandomServer)
	})
}

// startPartition splits the servers into a minority (1 or 2 servers) and a
// majority that cannot talk to each other. Clients can reach every server.
func (s *Sim) startPartition() {
	if s.now >= s.cfg.DurationMs {
		return
	}
	if s.rng.Chance(s.cfg.ShiftPartitionProb) && s.leader >= 0 && len(s.servers) == 5 {
		s.startShiftingPartition()
		return
	}
	size := 1 + int(s.rng.Intn(int64((len(s.servers)-1)/2)))
	var minority []int
	if s.rng.Chance(s.cfg.LeaderPartitionProb) && s.leader >= 0 {
		s.side[s.leader] = 1
		minority = append(minority, s.leader)
	}
	for len(minority) < size {
		id := int(s.rng.Intn(int64(len(s.servers))))
		if s.side[id] == 0 {
			s.side[id] = 1
			minority = append(minority, id)
		}
	}
	s.tracef("PARTITION servers %v cut off from the rest", minority)
	s.updateAvailability()
	s.after(s.rng.Range(s.cfg.PartitionMs[0], s.cfg.PartitionMs[1]), s.healPartition)
}

func (s *Sim) healPartition() {
	s.tracef("HEAL partition")
	for i := range s.side {
		s.side[i] = 0
	}
	s.updateAvailability()
	s.after(s.rng.Range(s.cfg.PartitionGapMs[0], s.cfg.PartitionGapMs[1]), s.startPartition)
}

// startShiftingPartition (5 servers): cut off two of the leader's followers,
// then move the cut to the other two (see Config.ShiftPartitionProb).
func (s *Sim) startShiftingPartition() {
	var followers []int
	for i := range s.servers {
		if i != s.leader {
			followers = append(followers, i)
		}
	}
	for i := len(followers) - 1; i > 0; i-- { // seeded shuffle
		j := int(s.rng.Intn(int64(i + 1)))
		followers[i], followers[j] = followers[j], followers[i]
	}
	first, second := followers[:2], followers[2:]
	for _, id := range first {
		s.side[id] = 1
	}
	s.tracef("PARTITION servers %v cut off from the rest (shifting)", first)
	s.updateAvailability()
	s.after(s.rng.Range(s.cfg.ShiftFirstMs[0], s.cfg.ShiftFirstMs[1]), func() {
		for i := range s.side {
			s.side[i] = 0
		}
		for _, id := range second {
			s.side[id] = 1
		}
		s.tracef("SHIFT partition: servers %v rejoin, servers %v cut off", first, second)
		s.updateAvailability()
		s.after(s.rng.Range(s.cfg.ShiftSecondMs[0], s.cfg.ShiftSecondMs[1]), s.healPartition)
	})
}

// ---- network ----

func (s *Sim) isServer(addr int) bool { return addr >= 0 && addr < len(s.servers) }

func (s *Sim) partitioned(from, to int) bool {
	return s.isServer(from) && s.isServer(to) && s.side[from] != s.side[to]
}

func (s *Sim) send(from, to int, m any) {
	if from == to {
		s.after(s.rng.Range(s.cfg.MinDelayMs, s.cfg.MaxDelayMs), func() { s.deliver(from, to, m) })
		return
	}
	if s.rng.Chance(s.cfg.DropProb) {
		s.tracef("drop %d->%d %s", from, to, describe(m))
		return
	}
	copies := 1
	if s.isServer(from) && s.isServer(to) && s.rng.Chance(s.cfg.DupProb) {
		copies = 2
	}
	for i := 0; i < copies; i++ {
		delay := s.rng.Range(s.cfg.MinDelayMs, s.cfg.MaxDelayMs)
		if s.isServer(from) && s.isServer(to) && s.rng.Chance(s.cfg.LongDelayProb) {
			delay = s.rng.Range(s.cfg.LongDelayMs[0], s.cfg.LongDelayMs[1])
			s.tracef("hold %d->%d %s for %dms", from, to, describe(m), delay)
		}
		s.after(delay, func() { s.deliver(from, to, m) })
	}
}

func (s *Sim) deliver(from, to int, m any) {
	if s.partitioned(from, to) {
		s.tracef("partitioned %d->%d %s", from, to, describe(m))
		return
	}
	if s.isServer(to) {
		ss := s.servers[to]
		if !ss.up {
			s.tracef("server %d down, lost %d->%d %s", to, from, to, describe(m))
			return
		}
		s.tracef("recv %d->%d %s", from, to, describe(m))
		ss.srv.Handle(from, m)
		return
	}
	s.clients[to-ClientBase].onReply(m)
}

// simEnv is the env.Env for one incarnation of one server.
type simEnv struct {
	s   *Sim
	ss  *serverState
	inc int
}

func (e *simEnv) ID() int                 { return e.ss.id }
func (e *simEnv) Peers() []int            { return e.s.peers }
func (e *simEnv) Send(to int, m any)      { e.s.send(e.ss.id, to, m) }
func (e *simEnv) Now() int64              { return e.s.now }
func (e *simEnv) Rand() uint64            { return e.s.rng.Uint64() }
func (e *simEnv) Disk() env.Disk          { return e.ss.disk }
func (e *simEnv) Logf(f string, a ...any) { e.s.tracef(f, a...) }

func (e *simEnv) Observe(ev env.Event) {
	switch ev := ev.(type) {
	case env.BecameLeader:
		e.s.hist.ObserveLeader(e.ss.id, ev.Term)
		if int(ev.Term) >= e.s.leaderTerm {
			e.s.leader, e.s.leaderTerm = e.ss.id, int(ev.Term)
		}
	case env.Applied:
		e.s.hist.ObserveApplied(e.ss.id, ev.Index, ev.Term, ev.Command)
	}
}

func (e *simEnv) SetTimer(delayMs int64, t any) {
	e.s.after(delayMs, func() {
		if !e.ss.up || e.ss.inc != e.inc {
			return // timer belonged to a crashed incarnation
		}
		e.ss.srv.Timer(t)
	})
}

// ---- clients ----

// client keeps one operation outstanding, retrying it (same Seq) on other
// servers until it is answered or OpTimeoutMs passes.
type client struct {
	s        *Sim
	id       int
	addr     int
	clientID uint64
	seq      uint64
	op       *history.Op
	deadline int64
	target   int    // server to try next (-1 = random)
	attempt  uint64 // invalidates timers of superseded attempts
}

func (c *client) start() {
	s := c.s
	if s.now >= s.cfg.DurationMs {
		return
	}
	c.seq++
	key := s.cfg.Keys[s.rng.Intn(int64(len(s.cfg.Keys)))]
	if s.rng.Chance(0.5) {
		value := fmt.Sprintf("c%d-%d", c.id, c.seq)
		c.op = s.hist.Begin(c.id, history.Put, key, value, s.now)
		s.tracef("client %d: put(%s, %s) [op#%d seq %d]", c.id, key, value, c.op.ID, c.seq)
	} else {
		c.op = s.hist.Begin(c.id, history.Get, key, "", s.now)
		s.tracef("client %d: get(%s) [op#%d seq %d]", c.id, key, c.op.ID, c.seq)
	}
	c.deadline = s.now + s.cfg.OpTimeoutMs
	c.send()
}

func (c *client) send() {
	s := c.s
	if c.op == nil {
		return
	}
	if s.now >= c.deadline {
		s.hist.TimeOut(c.op, s.now)
		s.tracef("client %d: op#%d timed out", c.id, c.op.ID)
		c.done()
		return
	}
	if c.target < 0 {
		c.target = int(s.rng.Intn(int64(len(s.servers))))
	}
	c.attempt++
	attempt := c.attempt
	if c.op.Kind == history.Put {
		s.send(c.addr, c.target, api.Put{ClientID: c.clientID, Seq: c.seq, Key: c.op.Key, Value: c.op.Value})
	} else {
		s.send(c.addr, c.target, api.Get{ClientID: c.clientID, Seq: c.seq, Key: c.op.Key})
	}
	s.after(s.cfg.AttemptTimeoutMs, func() {
		if c.op != nil && c.attempt == attempt {
			c.target = -1
			c.send()
		}
	})
}

func (c *client) onReply(m any) {
	s := c.s
	if c.op == nil {
		return
	}
	switch m := m.(type) {
	case api.PutOK:
		if m.ClientID != c.clientID || m.Seq != c.seq || c.op.Kind != history.Put {
			return
		}
		s.hist.Complete(c.op, s.now, m.Version, "")
		s.tracef("client %d: op#%d put ok version=%d", c.id, c.op.ID, m.Version)
	case api.GetOK:
		if m.ClientID != c.clientID || m.Seq != c.seq || c.op.Kind != history.Get {
			return
		}
		s.hist.Complete(c.op, s.now, m.Version, m.Value)
		s.tracef("client %d: op#%d get ok %q version=%d", c.id, c.op.ID, m.Value, m.Version)
	case api.NotLeader:
		if m.ClientID != c.clientID || m.Seq != c.seq {
			return
		}
		c.target = m.Leader
		c.attempt++ // cancel the pending attempt timer
		s.after(10, c.send)
		return
	default:
		return
	}
	c.done()
}

func (c *client) done() {
	c.op = nil
	c.attempt++
	c.s.after(c.s.rng.Range(0, c.s.cfg.MaxThinkMs), c.start)
}
