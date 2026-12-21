package raft

// broadcastAppend starts a new round: sends every follower the entries it is
// missing (or an empty heartbeat).
func (r *Raft) broadcastAppend() {
	r.round++
	for _, p := range r.others() {
		r.sendAppend(p)
	}
}

func (r *Raft) sendAppend(p int) {
	next := r.next[p]
	if next <= r.log.snapIndex {
		r.sendSnapshot(p)
		return
	}
	prev := next - 1
	prevTerm, _ := r.log.term(prev)
	r.env.Send(p, AppendEntries{
		Term:      r.term,
		Leader:    r.id,
		PrevIndex: prev,
		PrevTerm:  prevTerm,
		Entries:   r.log.slice(next, next+MaxBatch-1),
		Commit:    r.commit,
		Round:     r.round,
	})
}

func (r *Raft) onAppendEntries(from int, m AppendEntries) {
	if m.Term < r.term {
		// Reject without echoing m.Round. The reply carries our newer term,
		// and the leader of that term may be the sender's next incarnation,
		// whose rounds start again at zero after a restart: an old round
		// number would count as an answer to rounds we never saw, and let it
		// confirm a ReadIndex without a majority.
		r.env.Send(from, AppendReply{Term: r.term})
		return
	}
	if m.Term > r.term || r.role != follower {
		r.stepDown(m.Term)
	}
	r.leader = m.Leader
	r.resetElectionTimer()

	prev, prevTerm, entries := m.PrevIndex, m.PrevTerm, m.Entries
	// Entries at or below our snapshot are committed and already applied.
	if prev < r.log.snapIndex {
		skip := r.log.snapIndex - prev
		if uint64(len(entries)) <= skip {
			r.env.Send(from, AppendReply{Term: r.term, Success: true, Match: prev + uint64(len(entries)), Round: m.Round})
			return
		}
		entries = entries[skip:]
		prev, prevTerm = r.log.snapIndex, r.log.snapTerm
	}

	if t, ok := r.log.term(prev); !ok || t != prevTerm {
		hint := r.log.lastIndex()
		if ok && prev > 0 {
			hint = prev - 1
		}
		r.env.Send(from, AppendReply{Term: r.term, LastIndex: hint, Round: m.Round})
		return
	}

	// Append new entries. An existing entry is only removed if it conflicts
	// with the leader's (same index, different term), together with
	// everything after it. Entries that match are kept: this message may be
	// a delayed duplicate, and entries after it may already be committed.
	changed := false
	for i, e := range entries {
		if t, ok := r.log.term(e.Index); ok {
			if t == e.Term {
				continue
			}
			r.log.truncateFrom(e.Index)
		}
		r.log.append(entries[i:]...)
		changed = true
		break
	}
	if changed {
		r.persist()
	}

	// Only entries this message proved to match can be marked committed.
	match := prev + uint64(len(entries))
	if c := min(m.Commit, match); c > r.commit {
		r.commit = c
		r.applyCommitted()
	}
	r.env.Send(from, AppendReply{Term: r.term, Success: true, Match: match, Round: m.Round})
}

func (r *Raft) onAppendReply(from int, m AppendReply) {
	if m.Term > r.term {
		r.stepDown(m.Term)
		return
	}
	if r.role != leader || m.Term != r.term {
		return
	}
	r.ackRound[from] = max(r.ackRound[from], m.Round)

	if m.Success {
		r.match[from] = max(r.match[from], m.Match)
		r.next[from] = r.match[from] + 1
		r.advanceCommit()
		if r.next[from] <= r.log.lastIndex() {
			r.sendAppend(from)
		}
	} else {
		// Back up, but never below what we know matches.
		next := min(r.next[from]-1, m.LastIndex+1)
		r.next[from] = max(next, r.match[from]+1, 1)
		r.sendAppend(from)
	}
	r.serveReads()
}

// advanceCommit commits the highest index stored on a majority. Only entries
// from the current term are committed by counting replicas (Raft §5.4.2);
// earlier entries are committed indirectly, as a prefix of one of those.
func (r *Raft) advanceCommit() {
	for n := r.log.lastIndex(); n > r.commit; n-- {
		t, _ := r.log.term(n)
		if t != r.term {
			break
		}
		count := 0
		for _, p := range r.env.Peers() {
			if r.match[p] >= n {
				count++
			}
		}
		if count >= r.quorum() {
			r.commit = n
			r.applyCommitted()
			break
		}
	}
}
