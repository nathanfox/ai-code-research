package sim

import (
	"fmt"
	"os"
	"strconv"
	"testing"
)

func TestSameSeedSameRun(t *testing.T) {
	cfg := DefaultConfig()
	for seed := uint64(0); seed < 5; seed++ {
		a, b := Run(seed, cfg), Run(seed, cfg)
		if a.TraceHash != b.TraceHash || a.Events != b.Events {
			t.Fatalf("seed %d is not deterministic: hash %x vs %x, events %d vs %d",
				seed, a.TraceHash, b.TraceHash, a.Events, b.Events)
		}
	}
	if Run(1, cfg).TraceHash == Run(2, cfg).TraceHash {
		t.Fatal("different seeds produced identical traces")
	}
}

func TestWorkloadMakesProgress(t *testing.T) {
	r := Run(7, DefaultConfig())
	if r.Stats.OK < 50 {
		t.Fatalf("only %d operations succeeded; the fault settings are too harsh to be useful", r.Stats.OK)
	}
}

// TestSimulation runs DST_SEEDS seeds (default 1000) starting at DST_START.
func TestSimulation(t *testing.T) {
	seeds := envInt("DST_SEEDS", 1000)
	start := envInt("DST_START", 0)
	cfg := DefaultConfig()
	for i := 0; i < seeds; i++ {
		seed := uint64(start + i)
		r := Run(seed, cfg)
		if r.Violation != nil {
			t.Fatalf("seed %d: %s\n\nreplay with: go run ./cmd/dst -seed %d -trace", seed, r.Violation, seed)
		}
	}
}

func envInt(name string, def int) int {
	if v := os.Getenv(name); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil {
			panic(fmt.Sprintf("%s=%q is not an integer", name, v))
		}
		return n
	}
	return def
}
