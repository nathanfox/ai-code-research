// Package raft implements the Raft consensus algorithm (Ongaro & Ousterhout,
// "In Search of an Understandable Consensus Algorithm", 2014): leader
// election, log replication, log compaction with snapshots, and
// leader-confirmed reads (ReadIndex).
//
// A Raft value is single-threaded: its owner calls Handle, Timer and the
// public methods from one goroutine. All I/O goes through env.Env.
package raft

// Timing and size parameters.
const (
	ElectionMinMs = 300 // election timeout is random in [ElectionMinMs, ElectionMaxMs)
	ElectionMaxMs = 600
	HeartbeatMs   = 50 // leader heartbeat interval
	MaxBatch      = 32 // max entries per AppendEntries
	SnapshotEvery = 25 // take a snapshot after this many applied entries
)

// Entry is one log entry. A nil Command is a no-op, which a new leader
// appends to commit entries from earlier terms.
type Entry struct {
	Term    uint64
	Index   uint64
	Command []byte
}

// StateMachine is what Raft replicates. Raft calls it from the same
// goroutine as everything else.
type StateMachine interface {
	// Apply applies a committed entry. Entries arrive in log order, once each
	// per server lifetime (after a restart, replay starts after the snapshot).
	Apply(e Entry)
	// Snapshot serializes the state machine as of the last applied entry.
	Snapshot() []byte
	// Restore replaces the state machine with a snapshot.
	Restore(data []byte)
	// LostLeadership is called when this server stops being leader, so the
	// owner can abandon requests that were waiting on this term.
	LostLeadership()
}

type role int

const (
	follower role = iota
	candidate
	leader
)

func (r role) String() string {
	return [...]string{"follower", "candidate", "leader"}[r]
}

// ---- RPC messages ----

type RequestVote struct {
	Term      uint64
	Candidate int
	LastIndex uint64
	LastTerm  uint64
}

type VoteReply struct {
	Term    uint64
	Granted bool
}

// AppendEntries replicates entries and doubles as the heartbeat. Round
// identifies the leader's broadcast round; followers echo it so the leader
// can confirm it is still leader before serving reads.
type AppendEntries struct {
	Term      uint64
	Leader    int
	PrevIndex uint64
	PrevTerm  uint64
	Entries   []Entry
	Commit    uint64
	Round     uint64
}

// AppendReply: on success, Match is the last index known to match the
// leader's log. On failure, LastIndex is a hint for where to retry.
type AppendReply struct {
	Term      uint64
	Success   bool
	Match     uint64
	LastIndex uint64
	Round     uint64
}

// InstallSnapshot sends a follower the leader's snapshot when the follower
// needs entries the leader has already compacted away.
type InstallSnapshot struct {
	Term      uint64
	Leader    int
	Index     uint64 // last index covered by the snapshot
	IndexTerm uint64 // term of that entry
	Data      []byte
	Round     uint64
}

type SnapshotReply struct {
	Term  uint64
	Match uint64
	Round uint64
}

// ---- timers ----

type electionTimeout struct{ gen uint64 }
type heartbeatTick struct{ gen uint64 }
