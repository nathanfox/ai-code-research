package sim

import (
	"maps"
	"slices"
)

// simDisk models a disk behind an OS page cache. Writes land in the cache and
// reach the durable store either on Sync or after a random write-back delay.
// A crash throws away whatever is still in the cache.
//
// Write-back keeps order only per key, like files on a real filesystem: each
// write has its own delay, so two unsynced writes to different keys can
// become durable in either order, and a crash can keep the later one and lose
// the earlier one. A later write to the same key supersedes earlier ones.
// Only Sync orders writes across keys, which is all env.Disk promises.
type simDisk struct {
	s       *Sim
	node    int
	durable map[string][]byte
	pending []pendingWrite
	nextSeq uint64
}

type pendingWrite struct {
	seq  uint64
	key  string
	data []byte
}

func (d *simDisk) Write(key string, data []byte) {
	d.nextSeq++
	seq := d.nextSeq
	d.pending = append(d.pending, pendingWrite{seq: seq, key: key, data: slices.Clone(data)})
	d.s.after(d.s.rng.Range(0, d.s.cfg.FlushMaxMs), func() { d.writeBack(seq) })
}

// Sync makes every pending write durable, unless a crash is due inside it.
func (d *simDisk) Sync() {
	if ss := d.s.servers[d.node]; ss.crashInSync {
		d.s.crashInSync(ss) // does not return
	}
	for _, w := range d.pending {
		d.durable[w.key] = w.data
	}
	d.pending = nil
}

// writeBack makes the write with this seq durable, together with the earlier
// writes to the same key that it supersedes. Writes to other keys stay
// pending. It does nothing if the write was already flushed (by Sync or by a
// later write to its key) or lost in a crash.
func (d *simDisk) writeBack(seq uint64) {
	i := slices.IndexFunc(d.pending, func(w pendingWrite) bool { return w.seq == seq })
	if i < 0 {
		return
	}
	w := d.pending[i]
	d.durable[w.key] = w.data
	d.pending = slices.DeleteFunc(d.pending, func(p pendingWrite) bool {
		return p.key == w.key && p.seq <= seq
	})
}

func (d *simDisk) Read(key string) ([]byte, bool) {
	for i := len(d.pending) - 1; i >= 0; i-- {
		if d.pending[i].key == key {
			return slices.Clone(d.pending[i].data), true
		}
	}
	data, ok := d.durable[key]
	return slices.Clone(data), ok
}

func (d *simDisk) Keys() []string {
	set := maps.Clone(d.durable)
	if set == nil {
		set = map[string][]byte{}
	}
	for _, w := range d.pending {
		set[w.key] = nil
	}
	return slices.Sorted(maps.Keys(set))
}

// tornSync is a Sync cut short by power loss: each pending write, in order,
// is stored or not at random. Order per key holds because a later stored write
// overwrites an earlier one; across keys any subset can survive.
func (d *simDisk) tornSync() (kept, of int) {
	of = len(d.pending)
	d.pending = slices.DeleteFunc(d.pending, func(w pendingWrite) bool {
		if d.s.rng.Chance(0.5) {
			d.durable[w.key] = w.data
			kept++
			return true
		}
		return false
	})
	return kept, of
}

// crash drops the page cache and reports how many writes were lost.
func (d *simDisk) crash() int {
	lost := len(d.pending)
	d.pending = nil
	return lost
}
