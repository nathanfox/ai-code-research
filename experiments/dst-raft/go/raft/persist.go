package raft

import (
	"encoding/json"
)

// Disk layout:
//
//	raft/state     current term, vote, and the live log entries
//	raft/snapshot  the latest snapshot and the (index, term) it ends at
//
// Raft's safety depends on this state reaching stable storage before the
// server answers an RPC that relied on it, so persist always Syncs.
const (
	keyState    = "raft/state"
	keySnapshot = "raft/snapshot"
)

type diskState struct {
	Term      uint64
	VotedFor  int
	SnapIndex uint64
	SnapTerm  uint64
	Entries   []Entry
}

type diskSnapshot struct {
	Index uint64
	Term  uint64
	Data  []byte
}

// persist writes term, vote and log to disk and waits for it to be durable.
func (r *Raft) persist() {
	r.env.Disk().Write(keyState, mustJSON(diskState{
		Term:      r.term,
		VotedFor:  r.votedFor,
		SnapIndex: r.log.snapIndex,
		SnapTerm:  r.log.snapTerm,
		Entries:   r.log.entries,
	}))
	r.env.Disk().Sync()
}

// persistSnapshot makes the snapshot durable and then writes the state that
// refers to it. The Sync in between matters: the disk keeps no order between
// keys, so without it a crash could store the compacted state but not the
// snapshot that replaces the dropped entries.
func (r *Raft) persistSnapshot() {
	r.env.Disk().Write(keySnapshot, mustJSON(diskSnapshot{
		Index: r.log.snapIndex,
		Term:  r.log.snapTerm,
		Data:  r.snapshot,
	}))
	r.env.Disk().Sync()
	r.persist()
}

// load recovers persistent state after a (re)start.
func (r *Raft) load() {
	d := r.env.Disk()
	if raw, ok := d.Read(keyState); ok {
		var st diskState
		if err := json.Unmarshal(raw, &st); err != nil {
			panic("raft: corrupt state: " + err.Error())
		}
		r.term, r.votedFor = st.Term, st.VotedFor
		r.log = raftLog{snapIndex: st.SnapIndex, snapTerm: st.SnapTerm, entries: st.Entries}
	}
	if raw, ok := d.Read(keySnapshot); ok {
		var sn diskSnapshot
		if err := json.Unmarshal(raw, &sn); err != nil {
			panic("raft: corrupt snapshot: " + err.Error())
		}
		// The snapshot is written before the state, so it can be newer than
		// the log's base (a crash between the two writes). Re-base the log.
		if sn.Index > r.log.snapIndex {
			if t, ok := r.log.term(sn.Index); ok && t == sn.Term {
				r.log.compact(sn.Index, sn.Term)
			} else {
				r.log.reset(sn.Index, sn.Term)
			}
		}
		r.snapshot = sn.Data
		r.sm.Restore(sn.Data)
		r.applied = sn.Index
		r.commit = sn.Index
	}
}

func mustJSON(v any) []byte {
	b, err := json.Marshal(v)
	if err != nil {
		panic(err)
	}
	return b
}
