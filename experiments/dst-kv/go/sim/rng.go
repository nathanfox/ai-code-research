package sim

// rng is a SplitMix64 generator. It is implemented here, not taken from
// math/rand, so the sequence for a given seed never changes across Go
// versions and matches the .NET simulator's generator.
type rng struct{ state uint64 }

func newRng(seed uint64) *rng { return &rng{state: seed} }

func (r *rng) Uint64() uint64 {
	r.state += 0x9E3779B97F4A7C15
	z := r.state
	z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9
	z = (z ^ (z >> 27)) * 0x94D049BB133111EB
	return z ^ (z >> 31)
}

// Intn returns a value in [0, n).
func (r *rng) Intn(n int64) int64 {
	if n <= 0 {
		return 0
	}
	return int64(r.Uint64() % uint64(n))
}

// Range returns a value in [lo, hi].
func (r *rng) Range(lo, hi int64) int64 { return lo + r.Intn(hi-lo+1) }

// Chance returns true with probability p.
func (r *rng) Chance(p float64) bool {
	return float64(r.Uint64()>>11)/(1<<53) < p
}
