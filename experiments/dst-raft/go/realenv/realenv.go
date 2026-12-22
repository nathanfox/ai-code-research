// Package realenv runs the replicated key-value service on real goroutines,
// real timers and a real clock, with chaos-style fault injection (delays,
// drops, duplicates, partitions, crash/restart). It is the "ordinary
// integration test" control arm of the experiment: same code, same checker,
// no determinism and no replay.
//
// Disks here behave like a filesystem where every write survives a process
// crash (there is no simulated power loss), which is what most integration
// tests effectively assume.
package realenv

import (
	"context"
	"fmt"
	"math/rand/v2"
	"slices"
	"sync"
	"time"

	"dstraft/api"
	"dstraft/env"
	"dstraft/history"
	"dstraft/server"
)

const ClientBase = 1000

type Config struct {
	Servers, Clients int
	Keys             []string
	Duration         time.Duration
	AttemptTimeout   time.Duration
	OpTimeout        time.Duration
	MaxThink         time.Duration
	MinDelay         time.Duration
	MaxDelay         time.Duration
	DropProb         float64
	DupProb          float64
	CrashGap         [2]time.Duration
	Down             [2]time.Duration
	PartitionGap     [2]time.Duration
	PartitionLength  [2]time.Duration

	// Same meaning as in the simulator's Config.
	LongDelayProb       float64
	LongDelay           [2]time.Duration
	LeaderCrashProb     float64
	LeaderPartitionProb float64
	LivenessWindow      time.Duration // 0 disables the liveness check

	// Same meaning as in the simulator's Config.
	ShiftPartitionProb float64
	ShiftFirst         [2]time.Duration
	ShiftSecond        [2]time.Duration
}

func DefaultConfig() Config {
	ms := time.Millisecond
	return Config{
		Servers:         5,
		Clients:         5,
		Keys:            []string{"x", "y"},
		Duration:        6 * time.Second,
		AttemptTimeout:  250 * ms,
		OpTimeout:       2000 * ms,
		MaxThink:        20 * ms,
		MinDelay:        1 * ms,
		MaxDelay:        20 * ms,
		DropProb:        0.03,
		DupProb:         0.03,
		CrashGap:        [2]time.Duration{300 * ms, 1500 * ms},
		Down:            [2]time.Duration{50 * ms, 600 * ms},
		PartitionGap:    [2]time.Duration{500 * ms, 2000 * ms},
		PartitionLength: [2]time.Duration{200 * ms, 3000 * ms},

		LongDelayProb:       0.05,
		LongDelay:           [2]time.Duration{100 * ms, 3000 * ms},
		LeaderCrashProb:     0.5,
		LeaderPartitionProb: 0.5,
		LivenessWindow:      4 * time.Second,
		ShiftPartitionProb:  0.5,
		ShiftFirst:          [2]time.Duration{500 * ms, 2000 * ms},
		ShiftSecond:         [2]time.Duration{1000 * ms, 8000 * ms},
	}
}

// Run starts a cluster, drives the workload with faults for cfg.Duration,
// and returns the recorded history (times in microseconds).
func Run(cfg Config) *history.History {
	c := &cluster{cfg: cfg, start: time.Now(), hist: history.New(), leader: -1,
		rng:  rand.New(rand.NewPCG(uint64(time.Now().UnixNano()), 0)),
		side: make([]int, cfg.Servers)}
	for i := 0; i < cfg.Servers; i++ {
		c.peers = append(c.peers, i)
		c.disks = append(c.disks, &memDisk{data: map[string][]byte{}})
		c.servers = append(c.servers, nil)
	}
	for i := 0; i < cfg.Servers; i++ {
		c.startServer(i)
	}
	c.hist.ConfigureLiveness(cfg.LivenessWindow.Microseconds(), cfg.Duration.Microseconds())
	c.updateAvailability()
	ctx, cancel := context.WithTimeout(context.Background(), cfg.Duration)
	defer cancel()

	for i := 0; i < cfg.Clients; i++ {
		c.clients = append(c.clients, &client{c: c, id: i, clientID: uint64(i + 1), replies: make(chan any, 256), target: -1})
	}
	var wg sync.WaitGroup
	for _, cl := range c.clients {
		wg.Add(1)
		go func() { defer wg.Done(); cl.loop(ctx) }()
	}
	wg.Add(2)
	go func() { defer wg.Done(); c.crashLoop(ctx) }()
	go func() { defer wg.Done(); c.partitionLoop(ctx) }()
	wg.Wait()

	for i := range c.servers {
		c.stopServer(i)
	}
	return c.hist
}

type cluster struct {
	cfg     Config
	start   time.Time
	hist    *history.History
	peers   []int
	disks   []*memDisk
	clients []*client
	mu      sync.Mutex // guards servers, side, rng
	servers []*incarnation
	side    []int
	rng     *rand.Rand

	leader, leaderTerm int // most recent leader seen (guarded by mu)
}

func (c *cluster) micros() int64 { return time.Since(c.start).Microseconds() }

func (c *cluster) randRange(lo, hi time.Duration) time.Duration {
	c.mu.Lock()
	defer c.mu.Unlock()
	return lo + time.Duration(c.rng.Int64N(int64(hi-lo)+1))
}

func (c *cluster) chance(p float64) bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.rng.Float64() < p
}

func (c *cluster) intn(n int) int {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.rng.IntN(n)
}

// ---- servers ----

type item struct {
	from  int
	msg   any
	timer any
}

type incarnation struct {
	id    int
	inbox chan item
	quit  chan struct{}
	done  chan struct{}
}

func (c *cluster) startServer(id int) {
	inc := &incarnation{id: id, inbox: make(chan item, 8192), quit: make(chan struct{}), done: make(chan struct{})}
	srv := server.New(&realEnvImpl{c: c, inc: inc})
	srv.Start()
	go func() {
		defer close(inc.done)
		for {
			select {
			case <-inc.quit:
				return
			case it := <-inc.inbox:
				if it.timer != nil {
					srv.Timer(it.timer)
				} else {
					srv.Handle(it.from, it.msg)
				}
			}
		}
	}()
	c.mu.Lock()
	c.servers[id] = inc
	c.mu.Unlock()
}

func (c *cluster) stopServer(id int) {
	c.mu.Lock()
	inc := c.servers[id]
	c.servers[id] = nil
	c.mu.Unlock()
	if inc != nil {
		close(inc.quit)
		<-inc.done
	}
}

func (inc *incarnation) post(it item) {
	select {
	case inc.inbox <- it:
	default: // inbox full: drop, like an overloaded server
	}
}

// ---- network ----

func isServer(addr int) bool { return addr >= 0 && addr < ClientBase }

func (c *cluster) send(from, to int, m any) {
	if from != to && c.chance(c.cfg.DropProb) {
		return
	}
	copies := 1
	if from != to && isServer(from) && isServer(to) && c.chance(c.cfg.DupProb) {
		copies = 2
	}
	for i := 0; i < copies; i++ {
		delay := c.randRange(c.cfg.MinDelay, c.cfg.MaxDelay)
		if isServer(from) && isServer(to) && c.chance(c.cfg.LongDelayProb) {
			delay = c.randRange(c.cfg.LongDelay[0], c.cfg.LongDelay[1])
		}
		time.AfterFunc(delay, func() { c.deliver(from, to, m) })
	}
}

func (c *cluster) deliver(from, to int, m any) {
	c.mu.Lock()
	cut := isServer(from) && isServer(to) && c.side[from] != c.side[to]
	var inc *incarnation
	if isServer(to) {
		inc = c.servers[to]
	}
	c.mu.Unlock()
	if cut {
		return
	}
	if !isServer(to) {
		select {
		case c.clients[to-ClientBase].replies <- m:
		default:
		}
		return
	}
	if inc != nil {
		inc.post(item{from: from, msg: m})
	}
}

// ---- faults ----

func sleepCtx(ctx context.Context, d time.Duration) bool {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return false
	case <-t.C:
		return true
	}
}

func (c *cluster) crashLoop(ctx context.Context) {
	for sleepCtx(ctx, c.randRange(c.cfg.CrashGap[0], c.cfg.CrashGap[1])) {
		id := c.intn(c.cfg.Servers)
		if c.chance(c.cfg.LeaderCrashProb) {
			c.mu.Lock()
			if c.leader >= 0 && c.servers[c.leader] != nil {
				id = c.leader
			}
			c.mu.Unlock()
		}
		c.stopServer(id)
		c.updateAvailability()
		ok := sleepCtx(ctx, c.randRange(c.cfg.Down[0], c.cfg.Down[1]))
		c.startServer(id)
		c.updateAvailability()
		if !ok {
			return
		}
	}
}

func (c *cluster) partitionLoop(ctx context.Context) {
	for sleepCtx(ctx, c.randRange(c.cfg.PartitionGap[0], c.cfg.PartitionGap[1])) {
		if c.cfg.Servers == 5 && c.chance(c.cfg.ShiftPartitionProb) {
			if ok, shifted := c.shiftingPartition(ctx); shifted {
				if !ok {
					return
				}
				continue
			}
		}
		size := 1 + c.intn((c.cfg.Servers-1)/2)
		toLeader := c.chance(c.cfg.LeaderPartitionProb)
		c.mu.Lock()
		n := 0
		if toLeader && c.leader >= 0 {
			c.side[c.leader] = 1
			n++
		}
		for n < size {
			id := c.rng.IntN(c.cfg.Servers)
			if c.side[id] == 0 {
				c.side[id] = 1
				n++
			}
		}
		c.mu.Unlock()
		c.updateAvailability()
		ok := sleepCtx(ctx, c.randRange(c.cfg.PartitionLength[0], c.cfg.PartitionLength[1]))
		c.mu.Lock()
		for i := range c.side {
			c.side[i] = 0
		}
		c.mu.Unlock()
		c.updateAvailability()
		if !ok {
			return
		}
	}
}

// shiftingPartition cuts off two of the leader's followers, then moves the
// cut to the other two (see the simulator's Config.ShiftPartitionProb). It
// reports shifted=false, doing nothing, if no leader is known; ok=false if
// the context ended.
func (c *cluster) shiftingPartition(ctx context.Context) (ok, shifted bool) {
	c.mu.Lock()
	if c.leader < 0 {
		c.mu.Unlock()
		return true, false
	}
	var followers []int
	for i := 0; i < c.cfg.Servers; i++ {
		if i != c.leader {
			followers = append(followers, i)
		}
	}
	c.rng.Shuffle(len(followers), func(i, j int) { followers[i], followers[j] = followers[j], followers[i] })
	first, second := followers[:2], followers[2:]
	for _, id := range first {
		c.side[id] = 1
	}
	c.mu.Unlock()
	c.updateAvailability()
	ok = sleepCtx(ctx, c.randRange(c.cfg.ShiftFirst[0], c.cfg.ShiftFirst[1]))
	if ok {
		c.mu.Lock()
		for i := range c.side {
			c.side[i] = 0
		}
		for _, id := range second {
			c.side[id] = 1
		}
		c.mu.Unlock()
		c.updateAvailability()
		ok = sleepCtx(ctx, c.randRange(c.cfg.ShiftSecond[0], c.cfg.ShiftSecond[1]))
	}
	c.mu.Lock()
	for i := range c.side {
		c.side[i] = 0
	}
	c.mu.Unlock()
	c.updateAvailability()
	return ok, true
}

// updateAvailability tells the checker whether a majority of servers is up
// and on the same side of any partition.
func (c *cluster) updateAvailability() {
	c.mu.Lock()
	up := map[int]int{}
	for i, inc := range c.servers {
		if inc != nil {
			up[c.side[i]]++
		}
	}
	c.mu.Unlock()
	quorum := c.cfg.Servers/2 + 1
	c.hist.QuorumAvailable(c.micros(), up[0] >= quorum || up[1] >= quorum)
}

// ---- env ----

type realEnvImpl struct {
	c   *cluster
	inc *incarnation
}

func (e *realEnvImpl) ID() int             { return e.inc.id }
func (e *realEnvImpl) Peers() []int        { return e.c.peers }
func (e *realEnvImpl) Send(to int, m any)  { e.c.send(e.inc.id, to, m) }
func (e *realEnvImpl) Now() int64          { return time.Since(e.c.start).Milliseconds() }
func (e *realEnvImpl) Disk() env.Disk      { return e.c.disks[e.inc.id] }
func (e *realEnvImpl) Logf(string, ...any) {}
func (e *realEnvImpl) Rand() uint64 {
	e.c.mu.Lock()
	defer e.c.mu.Unlock()
	return e.c.rng.Uint64()
}
func (e *realEnvImpl) SetTimer(delayMs int64, t any) {
	inc := e.inc
	time.AfterFunc(time.Duration(delayMs)*time.Millisecond, func() { inc.post(item{timer: t}) })
}
func (e *realEnvImpl) Observe(ev env.Event) {
	switch ev := ev.(type) {
	case env.BecameLeader:
		e.c.hist.ObserveLeader(e.inc.id, ev.Term)
		e.c.mu.Lock()
		if int(ev.Term) >= e.c.leaderTerm {
			e.c.leader, e.c.leaderTerm = e.inc.id, int(ev.Term)
		}
		e.c.mu.Unlock()
	case env.Applied:
		e.c.hist.ObserveApplied(e.inc.id, ev.Index, ev.Term, ev.Command)
	}
}

// memDisk: every write is durable immediately (no power-loss simulation).
type memDisk struct {
	mu   sync.Mutex
	data map[string][]byte
}

func (d *memDisk) Write(key string, data []byte) {
	d.mu.Lock()
	defer d.mu.Unlock()
	d.data[key] = slices.Clone(data)
}
func (d *memDisk) Sync() {}
func (d *memDisk) Read(key string) ([]byte, bool) {
	d.mu.Lock()
	defer d.mu.Unlock()
	v, ok := d.data[key]
	return slices.Clone(v), ok
}
func (d *memDisk) Keys() []string {
	d.mu.Lock()
	defer d.mu.Unlock()
	keys := make([]string, 0, len(d.data))
	for k := range d.data {
		keys = append(keys, k)
	}
	slices.Sort(keys)
	return keys
}

// ---- clients ----

type client struct {
	c        *cluster
	id       int
	clientID uint64
	seq      uint64
	replies  chan any
	target   int
}

func (cl *client) loop(ctx context.Context) {
	c := cl.c
	for ctx.Err() == nil {
		key := c.cfg.Keys[c.intn(len(c.cfg.Keys))]
		cl.seq++
		var op *history.Op
		if c.intn(2) == 0 {
			op = c.hist.Begin(cl.id, history.Put, key, fmt.Sprintf("c%d-%d", cl.id, cl.seq), c.micros())
		} else {
			op = c.hist.Begin(cl.id, history.Get, key, "", c.micros())
		}
		cl.run(op)
		sleepCtx(ctx, c.randRange(0, c.cfg.MaxThink))
	}
}

// run retries op (same Seq) until answered or OpTimeout passes.
func (cl *client) run(op *history.Op) {
	c := cl.c
	deadline := time.Now().Add(c.cfg.OpTimeout)
	for time.Now().Before(deadline) {
		if cl.target < 0 {
			cl.target = c.intn(c.cfg.Servers)
		}
		if op.Kind == history.Put {
			c.send(ClientBase+cl.id, cl.target, api.Put{ClientID: cl.clientID, Seq: cl.seq, Key: op.Key, Value: op.Value})
		} else {
			c.send(ClientBase+cl.id, cl.target, api.Get{ClientID: cl.clientID, Seq: cl.seq, Key: op.Key})
		}
		attempt := time.NewTimer(c.cfg.AttemptTimeout)
	wait:
		for {
			select {
			case <-attempt.C:
				cl.target = -1
				break wait
			case m := <-cl.replies:
				switch m := m.(type) {
				case api.PutOK:
					if m.Seq == cl.seq && op.Kind == history.Put {
						attempt.Stop()
						c.hist.Complete(op, c.micros(), m.Version, "")
						return
					}
				case api.GetOK:
					if m.Seq == cl.seq && op.Kind == history.Get {
						attempt.Stop()
						c.hist.Complete(op, c.micros(), m.Version, m.Value)
						return
					}
				case api.NotLeader:
					if m.Seq == cl.seq {
						attempt.Stop()
						cl.target = m.Leader
						time.Sleep(10 * time.Millisecond)
						break wait
					}
				}
			}
		}
	}
	c.hist.TimeOut(op, c.micros())
}
