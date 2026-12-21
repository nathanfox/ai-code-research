package raft

import "slices"

// raftLog is the in-memory log. Entries up to snapIndex have been compacted
// into a snapshot; entries[i] has Index snapIndex+1+i.
type raftLog struct {
	snapIndex uint64
	snapTerm  uint64
	entries   []Entry
}

func (l *raftLog) lastIndex() uint64 { return l.snapIndex + uint64(len(l.entries)) }

func (l *raftLog) lastTerm() uint64 {
	if len(l.entries) == 0 {
		return l.snapTerm
	}
	return l.entries[len(l.entries)-1].Term
}

// term returns the term of the entry at index i, if the log still knows it
// (i is the snapshot's last index or a live entry).
func (l *raftLog) term(i uint64) (uint64, bool) {
	if i == l.snapIndex {
		return l.snapTerm, true
	}
	if i < l.snapIndex || i > l.lastIndex() {
		return 0, false
	}
	return l.entries[i-l.snapIndex-1].Term, true
}

// entry returns the live entry at index i. The caller must ensure
// snapIndex < i <= lastIndex.
func (l *raftLog) entry(i uint64) Entry {
	return l.entries[i-l.snapIndex-1]
}

// slice returns copies of the entries in [from, to].
func (l *raftLog) slice(from, to uint64) []Entry {
	if from <= l.snapIndex {
		from = l.snapIndex + 1
	}
	if to > l.lastIndex() {
		to = l.lastIndex()
	}
	if from > to {
		return nil
	}
	out := make([]Entry, 0, to-from+1)
	for i := from; i <= to; i++ {
		e := l.entry(i)
		e.Command = slices.Clone(e.Command)
		out = append(out, e)
	}
	return out
}

func (l *raftLog) append(es ...Entry) {
	for _, e := range es {
		e.Command = slices.Clone(e.Command)
		l.entries = append(l.entries, e)
	}
}

// truncateFrom removes every entry with Index >= i.
func (l *raftLog) truncateFrom(i uint64) {
	if i <= l.snapIndex {
		i = l.snapIndex + 1
	}
	if i > l.lastIndex() {
		return
	}
	l.entries = l.entries[:i-l.snapIndex-1]
}

// compact drops entries up to and including index, which becomes the new
// snapshot point. The entry at index must have term `term`.
func (l *raftLog) compact(index, term uint64) {
	if index <= l.snapIndex {
		return
	}
	if index >= l.lastIndex() {
		l.entries = nil
	} else {
		l.entries = slices.Clone(l.entries[index-l.snapIndex:])
	}
	l.snapIndex, l.snapTerm = index, term
}

// reset discards the whole log; the snapshot now ends at (index, term).
func (l *raftLog) reset(index, term uint64) {
	l.entries = nil
	l.snapIndex, l.snapTerm = index, term
}
