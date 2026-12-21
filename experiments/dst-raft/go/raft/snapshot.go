package raft

import "slices"

// maybeSnapshot compacts the log once enough entries have been applied.
func (r *Raft) maybeSnapshot() {
	if r.applied-r.log.snapIndex < SnapshotEvery {
		return
	}
	term, ok := r.log.term(r.applied)
	if !ok {
		return
	}
	r.snapshot = r.sm.Snapshot()
	r.log.compact(r.applied, term)
	r.persistSnapshot()
	r.env.Logf("server %d: snapshot through index %d", r.id, r.applied)
}

func (r *Raft) sendSnapshot(p int) {
	r.env.Send(p, InstallSnapshot{
		Term:      r.term,
		Leader:    r.id,
		Index:     r.log.snapIndex,
		IndexTerm: r.log.snapTerm,
		Data:      slices.Clone(r.snapshot),
		Round:     r.round,
	})
}

func (r *Raft) onInstallSnapshot(from int, m InstallSnapshot) {
	if m.Term < r.term {
		// No Round: see the same case in onAppendEntries.
		r.env.Send(from, SnapshotReply{Term: r.term})
		return
	}
	if m.Term > r.term || r.role != follower {
		r.stepDown(m.Term)
	}
	r.leader = m.Leader
	r.resetElectionTimer()

	if m.Index <= r.log.snapIndex {
		// We already have everything this snapshot covers.
		r.env.Send(from, SnapshotReply{Term: r.term, Match: m.Index, Round: m.Round})
		return
	}
	// Keep any log entries that follow the snapshot and agree with it.
	if t, ok := r.log.term(m.Index); ok && t == m.IndexTerm {
		r.log.compact(m.Index, m.IndexTerm)
	} else {
		r.log.reset(m.Index, m.IndexTerm)
	}
	r.snapshot = slices.Clone(m.Data)
	if r.applied < m.Index {
		r.sm.Restore(r.snapshot)
		r.applied = m.Index
	}
	r.commit = max(r.commit, m.Index)
	r.persistSnapshot()
	r.env.Logf("server %d: installed snapshot through index %d", r.id, m.Index)
	r.applyCommitted()
	r.env.Send(from, SnapshotReply{Term: r.term, Match: m.Index, Round: m.Round})
}

func (r *Raft) onSnapshotReply(from int, m SnapshotReply) {
	if m.Term > r.term {
		r.stepDown(m.Term)
		return
	}
	if r.role != leader || m.Term != r.term {
		return
	}
	r.ackRound[from] = max(r.ackRound[from], m.Round)
	r.match[from] = max(r.match[from], m.Match)
	r.next[from] = r.match[from] + 1
	r.advanceCommit()
	if r.next[from] <= r.log.lastIndex() {
		r.sendAppend(from)
	}
	r.serveReads()
}
