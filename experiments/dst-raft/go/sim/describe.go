package sim

import (
	"fmt"
	"strings"

	"dstraft/raft"
)

// describe renders a message compactly for traces.
func describe(m any) string {
	switch m := m.(type) {
	case raft.AppendEntries:
		var b strings.Builder
		fmt.Fprintf(&b, "AppendEntries{term=%d leader=%d prev=%d/t%d commit=%d round=%d entries=[",
			m.Term, m.Leader, m.PrevIndex, m.PrevTerm, m.Commit, m.Round)
		for i, e := range m.Entries {
			if i > 0 {
				b.WriteString(" ")
			}
			fmt.Fprintf(&b, "%d/t%d", e.Index, e.Term)
			if e.Command == nil {
				b.WriteString(":noop")
			} else {
				fmt.Fprintf(&b, ":%s", e.Command)
			}
		}
		b.WriteString("]}")
		return b.String()
	case raft.InstallSnapshot:
		return fmt.Sprintf("InstallSnapshot{term=%d leader=%d index=%d/t%d bytes=%d round=%d}",
			m.Term, m.Leader, m.Index, m.IndexTerm, len(m.Data), m.Round)
	default:
		return fmt.Sprintf("%T%+v", m, m)
	}
}
