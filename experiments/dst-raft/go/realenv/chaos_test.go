package realenv

import (
	"os"
	"strconv"
	"testing"
	"time"
)

// TestChaos runs the cluster on real goroutines with fault injection and
// checks the recorded history. Duration: CHAOS_MS (default 6000).
// Repeat with: go test ./realenv -run TestChaos -count=N
func TestChaos(t *testing.T) {
	cfg := DefaultConfig()
	if v := os.Getenv("CHAOS_MS"); v != "" {
		ms, err := strconv.Atoi(v)
		if err != nil {
			t.Fatalf("CHAOS_MS=%q: %v", v, err)
		}
		cfg.Duration = time.Duration(ms) * time.Millisecond
	}
	h := Run(cfg)
	st := h.Stats()
	t.Logf("%d operations, %d ok, %d timed out, %d leaders elected", st.Total, st.OK, st.Indeterminate, st.Leaders)
	if st.OK < 30 {
		t.Fatalf("only %d operations succeeded", st.OK)
	}
	if v := h.Check(); v != nil {
		t.Fatalf("consistency violation: %s", v)
	}
}
