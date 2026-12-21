// Package history records client operations and checks them against the
// store's consistency guarantees. It is shared by the deterministic simulator
// and the real-concurrency chaos harness.
//
// The checker is deliberately independent of package kv (it has its own
// timestamp ordering) so a bug in kv cannot also hide itself from the checker.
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
	// Indeterminate: the client gave up waiting. The operation may or may
	// not have taken effect.
	Indeterminate
)

// TS mirrors kv.TS but is ordered independently.
type TS struct {
	Counter uint64
	Writer  uint64
}

func (a TS) older(b TS) bool {
	if a.Counter != b.Counter {
		return a.Counter < b.Counter
	}
	return a.Writer < b.Writer
}

func (a TS) isZero() bool { return a.Counter == 0 && a.Writer == 0 }

func (a TS) String() string { return fmt.Sprintf("%d.%x", a.Counter, a.Writer) }

// Op is one client operation. Start and End are in the harness's time unit
// (milliseconds in the simulator, microseconds in the chaos harness).
type Op struct {
	ID     uint64
	Client int
	Kind   Kind
	Key    string
	Value  string // value written (put) or returned (get)
	Start  int64
	End    int64
	Status Status
	TS     TS
}

func (o Op) String() string {
	status := map[Status]string{Pending: "pending", OK: "ok", Indeterminate: "timeout"}[o.Status]
	return fmt.Sprintf("op#%d client=%d %s(%s)=%q ts=%s [%d..%d] %s",
		o.ID, o.Client, o.Kind, o.Key, o.Value, o.TS, o.Start, o.End, status)
}

// History is safe for concurrent use.
type History struct {
	mu  sync.Mutex
	ops []*Op
}

func New() *History { return &History{} }

func (h *History) Begin(client int, kind Kind, key, value string, start int64) *Op {
	h.mu.Lock()
	defer h.mu.Unlock()
	op := &Op{ID: uint64(len(h.ops) + 1), Client: client, Kind: kind, Key: key, Value: value, Start: start}
	h.ops = append(h.ops, op)
	return op
}

// Complete marks op as acknowledged. For gets, value is the value returned.
func (h *History) Complete(op *Op, end int64, ts TS, value string) {
	h.mu.Lock()
	defer h.mu.Unlock()
	op.End, op.Status, op.TS = end, OK, ts
	if op.Kind == Get {
		op.Value = value
	}
}

func (h *History) TimeOut(op *Op, end int64) {
	h.mu.Lock()
	defer h.mu.Unlock()
	op.End, op.Status = end, Indeterminate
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

type Stats struct{ Total, OK, Indeterminate int }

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
	return s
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

// Check verifies the history. It returns the first violation found, or nil.
//
// Invariants (per key, over acknowledged operations; "A before B" means A
// ended before B started in real time):
//
//	no-stale-read      a get returns a timestamp >= every put acknowledged before it started
//	monotonic-reads    a get returns a timestamp >= every get that finished before it started
//	write-order        a put that starts after another put was acknowledged gets a larger timestamp
//	valid-read         a get returns a value some client actually wrote (or nothing, at timestamp 0)
//	unique-timestamp   one timestamp never maps to two different values
func (h *History) Check() *Violation {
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
	return nil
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
		if r.TS.isZero() && r.Value == "" {
			continue
		}
		if r.TS.isZero() || !issued[r.Value] {
			return &Violation{"valid-read", "get returned a value no client wrote", []Op{r}}
		}
	}

	seen := map[TS]Op{}
	for _, op := range append(append([]Op{}, puts...), gets...) {
		if op.TS.isZero() {
			continue
		}
		if prev, ok := seen[op.TS]; ok && prev.Value != op.Value {
			return &Violation{"unique-timestamp", "two different values share timestamp " + op.TS.String(), []Op{prev, op}}
		}
		seen[op.TS] = op
	}

	for _, r := range gets {
		for _, w := range puts {
			if w.End < r.Start && r.TS.older(w.TS) {
				return &Violation{"no-stale-read", "get missed a put that was acknowledged before it started", []Op{w, r}}
			}
		}
	}

	for _, r2 := range gets {
		for _, r1 := range gets {
			if r1.End < r2.Start && r2.TS.older(r1.TS) {
				return &Violation{"monotonic-reads", "get returned an older value than an earlier get", []Op{r1, r2}}
			}
		}
	}

	for _, w2 := range puts {
		for _, w1 := range puts {
			if w1.End < w2.Start && !w1.TS.older(w2.TS) {
				return &Violation{"write-order", "later put did not get a larger timestamp", []Op{w1, w2}}
			}
		}
	}
	return nil
}
