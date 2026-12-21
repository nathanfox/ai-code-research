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
| R6 | `raft/persist.go` | Snapshot not synced before the state that refers to it | `persistSnapshot` writes the snapshot, then the compacted state, then syncs once. The disk keeps no order between keys, so a crash during that sync can store the state but not the snapshot; the restarted server's log starts after entries it no longer has (index panic or lost entries) | `Sync` after writing the snapshot, before `persist()` |

R6 was the clean code until pilot 1: four trial agents added the missing
`Sync` on their own. The simulator could not catch it then, because its disk
flushed writes in order and a crash never happened inside `Sync`. Both were
fixed (see the experiment README), the `Sync` was added to the clean code, and
its removal became R6.

## Measured detection (disk-model fix, 2026-12-21)

DST = failing seeds out of 2,000 (seeds 0–1999), with the current simulator
(unordered write-back, crashes inside `Sync`). Chaos = failing runs out of
10 × 6-second real-concurrency runs with the same fault rates; its disks are
always durable, so it cannot produce R6's crash at all. The clean code passes
10,000 DST seeds (3.0M client operations) and the chaos test.

| Bug | DST failing seeds | First failing seed | First violation | Chaos | Difficulty for DST |
|---|---|---|---|---|---|
| R1 | 689 | 2 | state-machine-safety | 4/10 | easy |
| R2 | 163 | 14 | no-stale-read | 1/10 | medium |
| R3 | 15 | 16 | exactly-once | 0/10 | hard |
| R4 | 16 | 14 | state-machine-safety | 0/10 | hard |
| R5 | 32 | 18 | state-machine-safety | 0/10 | hard |
| R6 | 12 | 126 | panic (log index out of range) | 0/10 (impossible) | hard |

The scaffold-validation numbers for R1–R5 under the earlier simulator (used
in pilot 1) were 703, 167, 21, 9 and 17 failing seeds; the fix changes every
seed's schedule, so the counts moved but not their order of magnitude.

Candidates tried and dropped because DST never caught them in 2,000 seeds:

- **Vote not persisted before replying:** needs a crash between the vote and the next write, plus a split election.
- **Commit of earlier-term entries by counting ("Figure 8"):** the no-op that each new leader appends closes the window.
- **Follower commit from `min(leaderCommit, lastIndex)`:** needs a leader commit beyond the batch the follower matched.

All three are real bugs. They need more targeted fault schedules to surface.
