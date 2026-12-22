// Package history records client operations and protocol events, and checks
// them against the store's guarantees. It is shared by the deterministic
// simulator and the real-concurrency chaos harness, and is independent of
// the store's own code.
package history

import (
	"fmt"
	"slices"
	"strings"
	"sync"
)

type Kind int

const (
	Put Kind = iota + 1
	Get
)

func (k Kind) String() string {
	if k == Put {
		return "put"
	}
	return "get"
}

type Status int

const (
	Pending Status = iota
	OK
	// Indeterminate: the client gave up. The operation may or may not have
	// taken effect.
	Indeterminate
)

// Op is one client operation (all its retries). Start and End are in the
// harness's time unit (ms in the simulator, µs in the chaos harness).
type Op struct {
	ID      uint64
	Client  int
	Kind    Kind
	Key     string
	Value   string // written (put) or returned (get)
	Start   int64
	End     int64
	Status  Status
	Version uint64 // log index of the write (put) or of the write returned (get)
}

func (o Op) String() string {
	status := map[Status]string{Pending: "pending", OK: "ok", Indeterminate: "timeout"}[o.Status]
	return fmt.Sprintf("op#%d client=%d %s(%s)=%q version=%d [%d..%d] %s",
		o.ID, o.Client, o.Kind, o.Key, o.Value, o.Version, o.Start, o.End, status)
}

// History is safe for concurrent use.
type History struct {
	mu            sync.Mutex
	ops           []*Op
	leaders       map[uint64][]int          // term -> servers that became leader in it
	applied       map[uint64]appliedCommand // log index -> first command seen applied there
	conflict      *Violation
	appliedEvents int

	// Liveness (see ConfigureLiveness): spans in which a majority of servers
	// was up and could reach each other.
	liveWindow, liveUntil int64
	spans                 []span
}

type span struct{ from, to int64 } // to < 0: still open

type appliedCommand struct {
	server  int
	term    uint64
	command string
}

func New() *History {
	return &History{leaders: map[uint64][]int{}, applied: map[uint64]appliedCommand{}}
}

func (h *History) Begin(client int, kind Kind, key, value string, start int64) *Op {
	h.mu.Lock()
	defer h.mu.Unlock()
	op := &Op{ID: uint64(len(h.ops) + 1), Client: client, Kind: kind, Key: key, Value: value, Start: start}
	h.ops = append(h.ops, op)
	return op
}

// Complete marks op as acknowledged. For gets, value is the value returned.
func (h *History) Complete(op *Op, end int64, version uint64, value string) {
	h.mu.Lock()
	defer h.mu.Unlock()
	op.End, op.Status, op.Version = end, OK, version
	if op.Kind == Get {
		op.Value = value
	}
}

func (h *History) TimeOut(op *Op, end int64) {
	h.mu.Lock()
	defer h.mu.Unlock()
	op.End, op.Status = end, Indeterminate
}

// ObserveLeader records that server became leader for term.
func (h *History) ObserveLeader(server int, term uint64) {
	h.mu.Lock()
	defer h.mu.Unlock()
	h.leaders[term] = append(h.leaders[term], server)
	if len(h.leaders[term]) > 1 && h.conflict == nil {
		h.conflict = &Violation{Invariant: "election-safety",
			Detail: fmt.Sprintf("servers %v all became leader in term %d", h.leaders[term], term)}
	}
}

// ObserveApplied records that server applied (term, command) at index.
func (h *History) ObserveApplied(server int, index, term uint64, command string) {
	h.mu.Lock()
	defer h.mu.Unlock()
	h.appliedEvents++
	prev, ok := h.applied[index]
	if !ok {
		h.applied[index] = appliedCommand{server: server, term: term, command: command}
		return
	}
	if (prev.term != term || prev.command != command) && h.conflict == nil {
		h.conflict = &Violation{Invariant: "state-machine-safety",
			Detail: fmt.Sprintf("index %d: server %d applied (term %d) %q, server %d applied (term %d) %q",
				index, prev.server, prev.term, prev.command, server, term, command)}
	}
}

// Ops returns a snapshot of all operations in issue order.
func (h *History) Ops() []Op {
	h.mu.Lock()
	defer h.mu.Unlock()
	out := make([]Op, len(h.ops))
	for i, op := range h.ops {
		out[i] = *op
	}
	return out
}

type Stats struct{ Total, OK, Indeterminate, Leaders, Applied int }

func (h *History) Stats() Stats {
	var s Stats
	for _, op := range h.Ops() {
		s.Total++
		switch op.Status {
		case OK:
			s.OK++
		case Indeterminate:
			s.Indeterminate++
		}
	}
	h.mu.Lock()
	defer h.mu.Unlock()
	for _, l := range h.leaders {
		s.Leaders += len(l)
	}
	s.Applied = h.appliedEvents
	return s
}

// ConfigureLiveness enables the liveness check: while a majority of servers
// is up and connected, some operation must complete in every stretch of
// window time units, up to until (the end of the workload). A window of 0
// disables it.
func (h *History) ConfigureLiveness(window, until int64) {
	h.mu.Lock()
	defer h.mu.Unlock()
	h.liveWindow, h.liveUntil = window, until
}

// QuorumAvailable records whether, from time t on, a majority of servers is
// up and can reach each other. Harnesses call it whenever that may change.
func (h *History) QuorumAvailable(t int64, available bool) {
	h.mu.Lock()
	defer h.mu.Unlock()
	open := len(h.spans) > 0 && h.spans[len(h.spans)-1].to < 0
	switch {
	case available && !open:
		h.spans = append(h.spans, span{from: t, to: -1})
	case !available && open:
		h.spans[len(h.spans)-1].to = t
	}
}

// checkLiveness finds a stretch of window time, inside a span where a
// majority was available, in which no operation completed.
func (h *History) checkLiveness(ops []Op) *Violation {
	h.mu.Lock()
	window, until, spans := h.liveWindow, h.liveUntil, slices.Clone(h.spans)
	h.mu.Unlock()
	if window <= 0 {
		return nil
	}
	var done []int64
	for _, op := range ops {
		if op.Status == OK {
			done = append(done, op.End)
		}
	}
	slices.Sort(done)
	for _, sp := range spans {
		to := sp.to
		if to < 0 || to > until {
			to = until
		}
		last := sp.from
		for _, t := range append(done, to) {
			if t <= last {
				continue
			}
			if t > to {
				t = to
			}
			if t-last > window {
				return &Violation{Invariant: "liveness",
					Detail: fmt.Sprintf("a majority of servers was up and connected from %d to %d, but no operation completed between %d and %d",
						sp.from, to, last, last+window)}
			}
			last = t
			if t == to {
				break
			}
		}
	}
	return nil
}

// Violation describes a broken invariant.
type Violation struct {
	Invariant string
	Detail    string
	Ops       []Op
}

func (v *Violation) String() string {
	var b strings.Builder
	fmt.Fprintf(&b, "%s: %s", v.Invariant, v.Detail)
	for _, op := range v.Ops {
		fmt.Fprintf(&b, "\n    %s", op)
	}
	return b.String()
}

// Check verifies the history and returns the first violation found, or nil.
//
// Protocol invariants (from Env.Observe events):
//
//	election-safety       at most one server becomes leader per term
//	state-machine-safety  every server applies the same command at a given log index
//	observability         if operations succeeded, servers reported leaders and applied entries
//
// Client invariants, per key, over acknowledged operations ("A before B"
// means A ended before B started in real time):
//
//	no-stale-read     a get returns a version >= every put acknowledged before it started
//	monotonic-reads   a get returns a version >= every get that finished before it started
//	write-order       a put that starts after another put was acknowledged gets a larger version
//	valid-read        a get returns a value some client actually wrote (or nothing, at version 0)
//	exactly-once      each put takes effect at one version: its value never shows up at two versions
//	unique-version    one version holds one value
//
// Liveness (only if ConfigureLiveness was called), checked after safety:
//
//	liveness          while a majority is up and connected, some operation completes in every window
func (h *History) Check() *Violation {
	h.mu.Lock()
	conflict := h.conflict
	h.mu.Unlock()
	if conflict != nil {
		return conflict
	}
	st := h.Stats()
	if st.OK > 0 && (st.Leaders == 0 || st.Applied == 0) {
		return &Violation{Invariant: "observability",
			Detail: fmt.Sprintf("%d operations succeeded but servers reported %d leaders and %d applied entries", st.OK, st.Leaders, st.Applied)}
	}

	ops := h.Ops()
	byKey := map[string][]Op{}
	for _, op := range ops {
		byKey[op.Key] = append(byKey[op.Key], op)
	}
	keys := make([]string, 0, len(byKey))
	for k := range byKey {
		keys = append(keys, k)
	}
	slices.Sort(keys)
	for _, k := range keys {
		if v := checkKey(byKey[k]); v != nil {
			return v
		}
	}
	return h.checkLiveness(ops)
}

func checkKey(ops []Op) *Violation {
	var puts, gets []Op
	issued := map[string]bool{}
	for _, op := range ops {
		if op.Kind == Put {
			issued[op.Value] = true
		}
		if op.Status != OK {
			continue
		}
		if op.Kind == Put {
			puts = append(puts, op)
		} else {
			gets = append(gets, op)
		}
	}

	for _, r := range gets {
		if r.Version == 0 && r.Value == "" {
			continue
		}
		if r.Version == 0 || !issued[r.Value] {
			return &Violation{"valid-read", "get returned a value no client wrote", []Op{r}}
		}
	}

	// Each value is written by exactly one put, so it must appear at one
	// version, and one version (log index) holds one value.
	versionOf := map[string]Op{}
	valueAt := map[uint64]Op{}
	for _, op := range append(append([]Op{}, puts...), gets...) {
		if op.Version == 0 {
			continue
		}
		if prev, ok := versionOf[op.Value]; ok && prev.Version != op.Version {
			return &Violation{"exactly-once", fmt.Sprintf("value %q took effect at versions %d and %d", op.Value, prev.Version, op.Version), []Op{prev, op}}
		}
		if prev, ok := valueAt[op.Version]; ok && prev.Value != op.Value {
			return &Violation{"unique-version", fmt.Sprintf("version %d holds both %q and %q", op.Version, prev.Value, op.Value), []Op{prev, op}}
		}
		versionOf[op.Value] = op
		valueAt[op.Version] = op
	}

	for _, r := range gets {
		for _, w := range puts {
			if w.End < r.Start && r.Version < w.Version {
				return &Violation{"no-stale-read", "get missed a put that was acknowledged before it started", []Op{w, r}}
			}
		}
	}
	for _, r2 := range gets {
		for _, r1 := range gets {
			if r1.End < r2.Start && r2.Version < r1.Version {
				return &Violation{"monotonic-reads", "get returned an older value than an earlier get", []Op{r1, r2}}
			}
		}
	}
	for _, w2 := range puts {
		for _, w1 := range puts {
			if w1.End < w2.Start && w2.Version <= w1.Version {
				return &Violation{"write-order", "later put did not get a larger version", []Op{w1, w2}}
			}
		}
	}
	return nil
}
