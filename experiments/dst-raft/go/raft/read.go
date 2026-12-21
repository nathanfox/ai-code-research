package raft

// Linearizable reads without writing to the log ("ReadIndex", Raft thesis
// §6.4): a leader may serve a read from its local state machine once
//
//  1. it has committed an entry in its current term (so its commit index is
//     at least as new as any write acknowledged before the read arrived),
//  2. a majority has acknowledged a heartbeat round sent after the read
//     arrived (so it was still the leader at that point), and
//  3. its state machine has applied up to the commit index from step 1.
//
// A deposed leader that skips step 2 can serve stale data.

type readRequest struct {
	index     uint64 // commit index to wait for; valid once haveIndex
	haveIndex bool
	round     uint64 // heartbeat round that must reach a majority
	ready     func()
}

// ReadIndex calls ready once it is safe to serve a linearizable read from
// the local state machine. It returns false if this server is not leader.
// If leadership is lost first, ready is never called.
func (r *Raft) ReadIndex(ready func()) bool {
	if r.role != leader {
		return false
	}
	r.broadcastAppend() // starts round r.round
	r.reads = append(r.reads, readRequest{round: r.round, ready: ready})
	r.serveReads()
	return true
}

func (r *Raft) committedInTerm() bool {
	t, ok := r.log.term(r.commit)
	return ok && t == r.term
}

func (r *Raft) roundConfirmed(round uint64) bool {
	acks := 1 // ourselves
	for _, p := range r.others() {
		if r.ackRound[p] >= round {
			acks++
		}
	}
	return acks >= r.quorum()
}

// serveReads releases every pending read whose conditions now hold.
func (r *Raft) serveReads() {
	if r.role != leader || len(r.reads) == 0 {
		return
	}
	var waiting []readRequest
	var ready []func()
	for _, q := range r.reads {
		if !q.haveIndex && r.committedInTerm() {
			q.index, q.haveIndex = r.commit, true
		}
		if q.haveIndex && r.roundConfirmed(q.round) && r.applied >= q.index {
			ready = append(ready, q.ready)
		} else {
			waiting = append(waiting, q)
		}
	}
	r.reads = waiting
	for _, f := range ready {
		f()
	}
}

func (r *Raft) failReads() { r.reads = nil }
