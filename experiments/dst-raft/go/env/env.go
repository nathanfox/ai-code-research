// Package env is the seam between the store and the world. The store (raft,
// kvsm, server) never touches time, randomness, goroutines, the OS or the
// network directly; it only uses Env. The deterministic simulator and the
// real-concurrency chaos harness each provide an implementation.
package env

// Env is everything one server can observe or affect.
type Env interface {
	// ID is this server's address. Servers are numbered 0..len(Peers())-1.
	ID() int
	// Peers returns the addresses of all servers, including this one.
	Peers() []int
	// Send delivers m to address `to` at some point in the future, or never.
	// Messages may be delayed, dropped, duplicated and reordered. The
	// receiver may get the same value more than once: never mutate a message
	// (or slices inside it) after sending it.
	Send(to int, m any)
	// SetTimer delivers t to the server's Timer method after delayMs
	// milliseconds, unless the server crashes first.
	SetTimer(delayMs int64, t any)
	// Now returns the current time in milliseconds.
	Now() int64
	// Rand returns a random 64-bit number.
	Rand() uint64
	// Disk is this server's persistent storage. It survives crashes.
	Disk() Disk
	// Logf records a debug line (shown in simulator traces).
	Logf(format string, args ...any)
	// Observe reports a protocol event to the test harness, which checks
	// cross-server safety properties with it (one leader per term, every
	// server applies the same command at each log index).
	Observe(e Event)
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

// Event is something a server reports through Env.Observe.
type Event interface{ isEvent() }

// BecameLeader: this server won the election for Term.
type BecameLeader struct {
	Term uint64
}

// Applied: this server applied the log entry at Index to its state machine.
// Command is the entry's command bytes (empty for no-op entries).
type Applied struct {
	Index   uint64
	Term    uint64
	Command string
}

func (BecameLeader) isEvent() {}
func (Applied) isEvent()      {}
