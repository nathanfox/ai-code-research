// Package realenv runs package kv on real goroutines, real timers and a real
// clock, with chaos-style fault injection (delays, drops, duplicates,
// partitions, crash/restart). It is the "ordinary integration test" control
// arm of the experiment: same code, same checker, no determinism and no
// replay.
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

	"dstkv/history"
	"dstkv/kv"
)

const ClientBase = 1000

type Config struct {
	Nodes, Clients  int
	Keys            []string
	Duration        time.Duration
	ClientTimeout   time.Duration
	MaxThink        time.Duration
	MinDelay        time.Duration
	MaxDelay        time.Duration
	DropProb        float64
	DupProb         float64
	CrashGap        [2]time.Duration
	Down            [2]time.Duration
	PartitionGap    [2]time.Duration
	PartitionLength [2]time.Duration
}

func DefaultConfig() Config {
	ms := time.Millisecond
	return Config{
		Nodes:           3,
		Clients:         5,
		Keys:            []string{"x", "y"},
		Duration:        3 * time.Second,
		ClientTimeout:   300 * ms,
		MaxThink:        20 * ms,
		MinDelay:        1 * ms,
		MaxDelay:        30 * ms,
		DropProb:        0.05,
		DupProb:         0.05,
		CrashGap:        [2]time.Duration{100 * ms, 600 * ms},
		Down:            [2]time.Duration{20 * ms, 300 * ms},
		PartitionGap:    [2]time.Duration{400 * ms, 1500 * ms},
		PartitionLength: [2]time.Duration{100 * ms, 800 * ms},
	}
}

// Run starts a cluster, drives the workload with faults for cfg.Duration,
// and returns the recorded history (times in microseconds).
func Run(cfg Config) *history.History {
	c := &cluster{cfg: cfg, start: time.Now(), hist: history.New(), isolated: -1,
		rng: rand.New(rand.NewPCG(uint64(time.Now().UnixNano()), 0))}
	for i := 0; i < cfg.Nodes; i++ {
		c.peers = append(c.peers, i)
		c.disks = append(c.disks, &memDisk{data: map[string][]byte{}})
		c.nodes = append(c.nodes, nil)
	}
	for i := 0; i < cfg.Nodes; i++ {
		c.startNode(i)
	}
	ctx, cancel := context.WithTimeout(context.Background(), cfg.Duration)
	defer cancel()

	var wg sync.WaitGroup
	for i := 0; i < cfg.Clients; i++ {
		cl := &client{c: c, id: i, replies: make(chan kv.Message, 64)}
		c.clients = append(c.clients, cl)
	}
	for _, cl := range c.clients {
		wg.Add(1)
		go func() { defer wg.Done(); cl.loop(ctx) }()
	}
	wg.Add(2)
	go func() { defer wg.Done(); c.crashLoop(ctx) }()
	go func() { defer wg.Done(); c.partitionLoop(ctx) }()
	wg.Wait()

	for i := range c.nodes {
		c.stopNode(i)
	}
	return c.hist
}

type cluster struct {
	cfg      Config
	start    time.Time
	hist     *history.History
	peers    []int
	disks    []*memDisk
	clients  []*client
	mu       sync.Mutex // guards nodes, isolated, rng
	nodes    []*incarnation
	isolated int
	rng      *rand.Rand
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

// ---- nodes ----

type item struct {
	from  int
	msg   kv.Message
	timer *kv.Timer
}

type incarnation struct {
	id    int
	inbox chan item
	quit  chan struct{}
	done  chan struct{}
}

func (c *cluster) startNode(id int) {
	inc := &incarnation{id: id, inbox: make(chan item, 4096), quit: make(chan struct{}), done: make(chan struct{})}
	node := kv.NewNode(&realEnvImpl{c: c, inc: inc})
	node.Start()
	go func() {
		defer close(inc.done)
		for {
			select {
			case <-inc.quit:
				return
			case it := <-inc.inbox:
				if it.timer != nil {
					node.Timer(*it.timer)
				} else {
					node.Handle(it.from, it.msg)
				}
			}
		}
	}()
	c.mu.Lock()
	c.nodes[id] = inc
	c.mu.Unlock()
}

func (c *cluster) stopNode(id int) {
	c.mu.Lock()
	inc := c.nodes[id]
	c.nodes[id] = nil
	c.mu.Unlock()
	if inc != nil {
		close(inc.quit)
		<-inc.done
	}
}

func (inc *incarnation) post(it item) {
	select {
	case inc.inbox <- it:
	default: // inbox full: drop, like an overloaded node
	}
}

// ---- network ----

func (c *cluster) send(from, to int, m kv.Message) {
	if from != to && c.chance(c.cfg.DropProb) {
		return
	}
	copies := 1
	if from != to && from < ClientBase && to < ClientBase && c.chance(c.cfg.DupProb) {
		copies = 2
	}
	for i := 0; i < copies; i++ {
		time.AfterFunc(c.randRange(c.cfg.MinDelay, c.cfg.MaxDelay), func() { c.deliver(from, to, m) })
	}
}

func (c *cluster) deliver(from, to int, m kv.Message) {
	c.mu.Lock()
	iso := c.isolated
	var inc *incarnation
	if to < ClientBase {
		inc = c.nodes[to]
	}
	c.mu.Unlock()
	if from != to && iso >= 0 && (from == iso || to == iso) {
		return
	}
	if to >= ClientBase {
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
		c.mu.Lock()
		id := c.rng.IntN(len(c.nodes))
		c.mu.Unlock()
		c.stopNode(id)
		ok := sleepCtx(ctx, c.randRange(c.cfg.Down[0], c.cfg.Down[1]))
		c.startNode(id)
		if !ok {
			return
		}
	}
}

func (c *cluster) partitionLoop(ctx context.Context) {
	for sleepCtx(ctx, c.randRange(c.cfg.PartitionGap[0], c.cfg.PartitionGap[1])) {
		c.mu.Lock()
		c.isolated = c.rng.IntN(len(c.nodes))
		c.mu.Unlock()
		ok := sleepCtx(ctx, c.randRange(c.cfg.PartitionLength[0], c.cfg.PartitionLength[1]))
		c.mu.Lock()
		c.isolated = -1
		c.mu.Unlock()
		if !ok {
			return
		}
	}
}

// ---- env ----

type realEnvImpl struct {
	c   *cluster
	inc *incarnation
}

func (e *realEnvImpl) ID() int                   { return e.inc.id }
func (e *realEnvImpl) Peers() []int              { return e.c.peers }
func (e *realEnvImpl) Send(to int, m kv.Message) { e.c.send(e.inc.id, to, m) }
func (e *realEnvImpl) Now() int64                { return time.Since(e.c.start).Milliseconds() }
func (e *realEnvImpl) Disk() kv.Disk             { return e.c.disks[e.inc.id] }
func (e *realEnvImpl) Logf(string, ...any)       {}
func (e *realEnvImpl) Rand() uint64 {
	e.c.mu.Lock()
	defer e.c.mu.Unlock()
	return e.c.rng.Uint64()
}
func (e *realEnvImpl) SetTimer(delayMs int64, t kv.Timer) {
	inc := e.inc
	time.AfterFunc(time.Duration(delayMs)*time.Millisecond, func() { inc.post(item{timer: &t}) })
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
	c       *cluster
	id      int
	n       int
	replies chan kv.Message
}

func (cl *client) loop(ctx context.Context) {
	c := cl.c
	for ctx.Err() == nil {
		c.mu.Lock()
		key := c.cfg.Keys[c.rng.IntN(len(c.cfg.Keys))]
		coord := c.rng.IntN(c.cfg.Nodes)
		isPut := c.rng.IntN(2) == 0
		c.mu.Unlock()
		cl.n++
		var op *history.Op
		if isPut {
			value := fmt.Sprintf("c%d-%d", cl.id, cl.n)
			op = c.hist.Begin(cl.id, history.Put, key, value, c.micros())
			c.send(ClientBase+cl.id, coord, kv.ClientPut{OpID: op.ID, Key: key, Value: value})
		} else {
			op = c.hist.Begin(cl.id, history.Get, key, "", c.micros())
			c.send(ClientBase+cl.id, coord, kv.ClientGet{OpID: op.ID, Key: key})
		}
		cl.await(op)
		sleepCtx(ctx, c.randRange(0, c.cfg.MaxThink))
	}
}

func (cl *client) await(op *history.Op) {
	c := cl.c
	timeout := time.NewTimer(c.cfg.ClientTimeout)
	defer timeout.Stop()
	for {
		select {
		case <-timeout.C:
			c.hist.TimeOut(op, c.micros())
			return
		case m := <-cl.replies:
			switch m := m.(type) {
			case kv.ClientPutOK:
				if m.OpID == op.ID {
					c.hist.Complete(op, c.micros(), history.TS(m.TS), "")
					return
				}
			case kv.ClientGetOK:
				if m.OpID == op.ID {
					c.hist.Complete(op, c.micros(), history.TS(m.TS), m.Value)
					return
				}
			}
		}
	}
}
