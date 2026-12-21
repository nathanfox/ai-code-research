package sim

import (
	"maps"
	"slices"
)

// simDisk models a disk behind an OS page cache. Writes land in the cache and
// reach the durable store either on Sync or after a random write-back delay.
// A crash throws away whatever is still in the cache.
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
	d.s.after(d.s.rng.Range(0, d.s.cfg.FlushMaxMs), func() { d.flushThrough(seq) })
}

func (d *simDisk) Sync() { d.flushThrough(d.nextSeq) }

// flushThrough makes every pending write with seq <= upTo durable, in order.
func (d *simDisk) flushThrough(upTo uint64) {
	i := 0
	for ; i < len(d.pending) && d.pending[i].seq <= upTo; i++ {
		d.durable[d.pending[i].key] = d.pending[i].data
	}
	d.pending = d.pending[i:]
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

// crash drops the page cache and reports how many writes were lost.
func (d *simDisk) crash() int {
	lost := len(d.pending)
	d.pending = nil
	return lost
}
