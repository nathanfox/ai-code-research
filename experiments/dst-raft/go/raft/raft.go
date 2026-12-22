package raft

import (
	"dstraft/env"
)

// Raft is one consensus participant.
type Raft struct {
	env env.Env
	sm  StateMachine
	id  int

	// Persistent state (see persist.go).
	term     uint64
	votedFor int // -1 if none in this term
	log      raftLog
	snapshot []byte // state machine snapshot covering log.snapIndex

	// Volatile state.
	role    role
	leader  int // believed leader, -1 if unknown
	commit  uint64
	applied uint64
	votes   map[int]bool

	// Leader state.
	next     map[int]uint64
	match    map[int]uint64
	round    uint64         // current heartbeat/broadcast round
	ackRound map[int]uint64 // highest round each follower answered in this term
	reads    []readRequest

	electionGen  uint64
	heartbeatGen uint64
}

// New creates a Raft participant. Call Start before anything else.
func New(e env.Env, sm StateMachine) *Raft {
	return &Raft{env: e, sm: sm, id: e.ID(), votedFor: -1, leader: -1}
}

// Start recovers persistent state from disk and starts the election timer.
func (r *Raft) Start() {
	r.load()
	r.role = follower
	r.resetElectionTimer()
}

// ---- public API used by the server ----

func (r *Raft) IsLeader() bool { return r.role == leader }

// Leader returns the server believed to be leader, or -1.
func (r *Raft) Leader() int { return r.leader }

func (r *Raft) Term() uint64 { return r.term }

// Propose appends a command to the leader's log and starts replicating it.
// It returns the entry's index and term; the command is committed if and
// when an entry with that index and term is applied. ok is false if this
// server is not the leader.
func (r *Raft) Propose(command []byte) (index, term uint64, ok bool) {
	if r.role != leader {
		return 0, 0, false
	}
	e := Entry{Term: r.term, Index: r.log.lastIndex() + 1, Command: command}
	r.log.append(e)
	r.persist()
	r.match[r.id] = e.Index
	r.broadcastAppend()
	r.advanceCommit()
	return e.Index, e.Term, true
}

// ---- message and timer dispatch ----

// Handle processes a Raft message. It returns false if m is not one.
func (r *Raft) Handle(from int, m any) bool {
	switch m := m.(type) {
	case RequestVote:
		r.onRequestVote(from, m)
	case VoteReply:
		r.onVoteReply(from, m)
	case AppendEntries:
		r.onAppendEntries(from, m)
	case AppendReply:
		r.onAppendReply(from, m)
	case InstallSnapshot:
		r.onInstallSnapshot(from, m)
	case SnapshotReply:
		r.onSnapshotReply(from, m)
	default:
		return false
	}
	return true
}

// Timer processes a Raft timer. It returns false if t is not one.
func (r *Raft) Timer(t any) bool {
	switch t := t.(type) {
	case electionTimeout:
		if t.gen == r.electionGen && r.role != leader {
			r.startElection()
		}
	case heartbeatTick:
		if t.gen == r.heartbeatGen && r.role == leader {
			r.broadcastAppend()
			r.env.SetTimer(HeartbeatMs, heartbeatTick{gen: r.heartbeatGen})
		}
	default:
		return false
	}
	return true
}

// ---- shared helpers ----

func (r *Raft) quorum() int { return len(r.env.Peers())/2 + 1 }

func (r *Raft) others() []int {
	out := make([]int, 0, len(r.env.Peers())-1)
	for _, p := range r.env.Peers() {
		if p != r.id {
			out = append(out, p)
		}
	}
	return out
}

// stepDown moves to term (if newer) and becomes a follower.
func (r *Raft) stepDown(term uint64) {
	wasLeader := r.role == leader
	if term > r.term {
		r.term = term
		r.votedFor = -1
		r.leader = -1
		r.persist()
	}
	r.role = follower
	if wasLeader {
		r.env.Logf("server %d: stepping down in term %d", r.id, r.term)
		r.failReads()
		r.sm.LostLeadership()
		// A leader keeps no election timer, so start one: a follower must
		// eventually stand for election if it hears from no leader, or a
		// deposed leader whose vote the others need (because its log is
		// ahead of theirs) would block every election.
		r.resetElectionTimer()
	}
}

// applyCommitted applies every committed entry not yet applied, then
// compacts the log if it has grown enough.
func (r *Raft) applyCommitted() {
	for r.applied < r.commit && r.applied < r.log.lastIndex() {
		r.applied++
		e := r.log.entry(r.applied)
		r.sm.Apply(e)
		r.env.Observe(env.Applied{Index: e.Index, Term: e.Term, Command: string(e.Command)})
	}
	r.maybeSnapshot()
	r.serveReads()
}
