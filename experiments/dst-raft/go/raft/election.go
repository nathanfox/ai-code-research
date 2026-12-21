package raft

import "dstraft/env"

func (r *Raft) resetElectionTimer() {
	r.electionGen++
	span := uint64(ElectionMaxMs - ElectionMinMs)
	delay := int64(ElectionMinMs) + int64(r.env.Rand()%span)
	r.env.SetTimer(delay, electionTimeout{gen: r.electionGen})
}

func (r *Raft) startElection() {
	r.term++
	r.role = candidate
	r.votedFor = r.id
	r.leader = -1
	r.votes = map[int]bool{r.id: true}
	r.persist()
	r.resetElectionTimer()
	r.env.Logf("server %d: starting election for term %d", r.id, r.term)
	req := RequestVote{Term: r.term, Candidate: r.id, LastIndex: r.log.lastIndex(), LastTerm: r.log.lastTerm()}
	for _, p := range r.others() {
		r.env.Send(p, req)
	}
	r.maybeWin()
}

// logUpToDate reports whether a candidate whose log ends at (lastTerm,
// lastIndex) is at least as up to date as ours (Raft §5.4.1): compare the
// last terms first; only if they are equal does the longer log win.
func (r *Raft) logUpToDate(lastTerm, lastIndex uint64) bool {
	if lastTerm != r.log.lastTerm() {
		return lastTerm > r.log.lastTerm()
	}
	return lastIndex >= r.log.lastIndex()
}

func (r *Raft) onRequestVote(from int, m RequestVote) {
	if m.Term > r.term {
		r.stepDown(m.Term)
	}
	granted := false
	if m.Term == r.term &&
		(r.votedFor == -1 || r.votedFor == m.Candidate) &&
		r.logUpToDate(m.LastTerm, m.LastIndex) {
		granted = true
		r.votedFor = m.Candidate
		r.persist()
		r.resetElectionTimer()
	}
	r.env.Send(from, VoteReply{Term: r.term, Granted: granted})
}

func (r *Raft) onVoteReply(from int, m VoteReply) {
	if m.Term > r.term {
		r.stepDown(m.Term)
		return
	}
	if r.role != candidate || m.Term != r.term || !m.Granted {
		return
	}
	r.votes[from] = true
	r.maybeWin()
}

func (r *Raft) maybeWin() {
	if r.role != candidate || len(r.votes) < r.quorum() {
		return
	}
	r.becomeLeader()
}

func (r *Raft) becomeLeader() {
	r.role = leader
	r.leader = r.id
	r.next = map[int]uint64{}
	r.match = map[int]uint64{}
	r.ackRound = map[int]uint64{}
	for _, p := range r.env.Peers() {
		r.next[p] = r.log.lastIndex() + 1
		r.match[p] = 0
	}
	r.env.Logf("server %d: became leader for term %d", r.id, r.term)
	r.env.Observe(env.BecameLeader{Term: r.term})

	// A no-op entry from the new term lets the leader commit everything
	// before it (Raft §5.4.2) and is what ReadIndex waits for.
	noop := Entry{Term: r.term, Index: r.log.lastIndex() + 1}
	r.log.append(noop)
	r.persist()
	r.match[r.id] = noop.Index

	r.heartbeatGen++
	r.broadcastAppend()
	r.env.SetTimer(HeartbeatMs, heartbeatTick{gen: r.heartbeatGen})
	r.advanceCommit()
}
