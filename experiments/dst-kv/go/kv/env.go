// Package kv implements a small replicated key-value store.
//
// Every key is an independent multi-writer atomic register replicated on all
// nodes using a two-phase quorum protocol (in the style of ABD):
//
//   - Put: query a majority for the newest timestamp, pick a larger one,
//     then store (timestamp, value) on a majority.
//   - Get: query a majority for the newest (timestamp, value), write it back
//     to a majority, then answer.
//
// Any node can coordinate any client operation. The intended guarantee is
// linearizability: once a Put is acknowledged, every later Get returns that
// value or a newer one, even when nodes crash and restart and the network
// delays, drops, duplicates and partitions messages.
//
// DETERMINISM RULES (enforced by tools/detlint): code in this package must
// not touch time, randomness, goroutines, the OS or the network directly.
// Everything goes through Env. This is what lets the same code run inside
// the deterministic simulator and on real infrastructure.
package kv

// Env is the only way a Node can observe or affect the outside world.
type Env interface {
	// ID is this node's address. Nodes are numbered 0..len(Peers())-1.
	ID() int
	// Peers returns the addresses of all nodes, including this one.
	Peers() []int
	// Send delivers m to address `to` at some point in the future, or never.
	// Messages may be delayed, dropped, duplicated and reordered.
	Send(to int, m Message)
	// SetTimer calls Node.Timer(t) after delayMs milliseconds, unless the
	// node crashes first.
	SetTimer(delayMs int64, t Timer)
	// Now returns the current time in milliseconds.
	Now() int64
	// Rand returns a random 64-bit number.
	Rand() uint64
	// Disk is this node's persistent storage. It survives crashes.
	Disk() Disk
	// Logf records a debug line (shown in simulator traces).
	Logf(format string, args ...any)
}

// Disk is a key-value store with page-cache semantics: Write is buffered and
// only guaranteed to survive a crash after a subsequent Sync.
type Disk interface {
	Write(key string, data []byte)
	Sync()
	Read(key string) ([]byte, bool)
	// Keys returns all stored keys in sorted order.
	Keys() []string
}
