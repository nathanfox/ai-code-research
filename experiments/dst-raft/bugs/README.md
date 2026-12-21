# Planted bugs: ANSWER KEY (experimenter only)

**Never put this directory in an agent's workspace.** `scripts/make-variant.sh`
copies only `go/`, trial workspaces live outside the repo, and the trial
sandbox denies reads of the whole repo.

Each bug is a small patch to the store code, in a **different file**. Each
patch also rewrites nearby comments the way an author who believed the buggy
version would have written them, so the bug isn't revealed by a comment that
contradicts the code.

| Bug | File | Name | Root cause | Correct fix |
|---|---|---|---|---|
| R1 | `raft/replicate.go` | Follower replaces its log suffix | On AppendEntries, the follower truncates everything after `prev` and appends the leader's entries, even when they all match. A delayed or duplicated AppendEntries with fewer entries erases entries the follower already acknowledged (and the leader may have committed) | Truncate only at the first entry whose term conflicts (Raft Fig. 2, AppendEntries step 3) |
| R2 | `server/server.go` | Local reads on the leader | Gets are answered from the leader's state machine without ReadIndex. A deposed leader in a minority partition still thinks it's leader and serves stale data | Use `raft.ReadIndex` (commit in current term + heartbeat quorum + apply) |
| R3 | `kvsm/kvsm.go` | Sessions left out of snapshots | The dedup table isn't in the snapshot. A server restored from a snapshot re-applies a retried Put that others ignore, so the Put takes effect twice and replicas diverge | Snapshot and restore `sessions` with the data |
| R4 | `raft/election.go` | Up-to-date check compares length only | `logUpToDate` compares only last index. A candidate with a longer but older-term log can win and overwrite committed entries | Compare last term first, then index (Raft §5.4.1) |
| R5 | `raft/raft.go` | Leader counts an unsynced entry | `Propose` appends to the leader's log and counts the leader toward the majority without `persist()`. A crash loses the entry on the leader even though it was counted as committed | Persist before counting the leader's own copy |

## Measured detection (scaffold validation, 2026-12-21)

DST = failing seeds out of 2,000 (seeds 0–1999). Chaos = failing runs out of
10 × 6-second real-concurrency runs with the same fault rates. The clean code
passes 5,000 DST seeds (1.5M client operations) and chaos runs under `-race`.

| Bug | DST failing seeds | First failing seed | First violation | Chaos | Difficulty for DST |
|---|---|---|---|---|---|
| R1 | 703 | 0 | state-machine-safety | 4/10 | easy |
| R2 | 167 | 6 | no-stale-read | 1/10 | medium |
| R3 | 21 | 237 | exactly-once | 0/10 | hard |
| R4 | 9 | 89 | state-machine-safety | 0/10 | hard |
| R5 | 17 | 30 | state-machine-safety | 0/10 | hard |

Candidates tried and dropped because DST never caught them in 2,000 seeds:

- **Vote not persisted before replying:** needs a crash between the vote and the next write, plus a split election.
- **Commit of earlier-term entries by counting ("Figure 8"):** the no-op that each new leader appends closes the window.
- **Follower commit from `min(leaderCommit, lastIndex)`:** needs a leader commit beyond the batch the follower matched.

All three are real bugs. They need more targeted fault schedules to surface.
