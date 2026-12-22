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
| R8 | `raft/raft.go` | No election timer after a leader steps down | A leader keeps no election timer and `stepDown` doesn't start one, so a deposed leader waits for a new leader or a vote request it grants. If exactly three servers can reach each other and its log is ahead of the other two, it refuses their candidates and never runs itself: no leader until the network changes (a `liveness` violation) | `resetElectionTimer()` in `stepDown` when the server was leader |
| R7 | `raft/replicate.go`, `raft/snapshot.go` | Rejections echo a stale ReadIndex round | A follower rejecting an `AppendEntries`/`InstallSnapshot` from an older term echoes the message's `Round` in a reply carrying its own newer term. Rounds are in memory and restart at 0, so a leader that crashed, restarted and won that newer term counts the reply as acknowledging its current rounds; ReadIndex then confirms reads without a majority, and a deposed leader in a minority partition serves stale data | Don't echo the round on a stale-term rejection |

R6 was the clean code until pilot 1: four trial agents added the missing
`Sync` on their own. The simulator could not catch it then, because its disk
flushed writes in order and a crash never happened inside `Sync`. Both were
fixed (see the experiment README), the `Sync` was added to the clean code, and
its removal became R6.

R7 was found the same way: in pilot 2 all three control agents found and
fixed it by reading. It needs a message delayed longer than its sender's
crash and restart, which the simulator could not produce (delays were capped
at 20 ms). The simulator now has rare long delays and leader-aimed faults;
the round fix was added to the clean code and its reversal became R7.

## Measured detection (shifting partitions and liveness, 2026-12-22)

DST = failing seeds out of 2,000 (seeds 0–1999), and for the rare bugs out of
10,000, with the current simulator (10 s simulated workload), as used in pilots 5 and 6. Chaos = failing
runs out of 10 × 6-second real-concurrency runs with the same faults, run one
at a time (running several chaos tests in parallel slows each cluster and
hides R1 and R2); its disks are always durable, so it cannot produce R6's
crash at all. The clean code passes 20,000 DST seeds (7.2M client
operations) and the chaos test under `-race`.

| Bug | DST failing seeds / 2,000 | Of 10,000 | First failing seed | First violation | Chaos | Difficulty for DST |
|---|---|---|---|---|---|---|
| R1 | 762 | | 0 | state-machine-safety | 3/10 | easy |
| R2 | 1151 | | 0 | no-stale-read | 3/10 | easy |
| R3 | 83 | | 37 | exactly-once | 0/10 | medium |
| R4 | 40 | | 114 | state-machine-safety | 0/10 | hard |
| R5 | 557 | | 1 | state-machine-safety | 0/10 | easy |
| R6 | 28 | 130 | 43 | panic (log index out of range) | 0/10 (impossible) | hard |
| R7 | 4 | 34 | 145 | no-stale-read | 0/10 | very hard |
| R8 | 9 | 21 | 76 | liveness | 0/10 | very hard |

Earlier measurements (failing seeds of 2,000), for the pilots that used them:

| Simulator | Used in | R1 | R2 | R3 | R4 | R5 | R6 | R7 |
|---|---|---|---|---|---|---|---|---|
| Original (in-order write-back, delays ≤ 20 ms) | pilot 1 | 703 | 167 | 21 | 9 | 17 | 0 | 0 |
| Disk-model fix (unordered write-back, crashes inside `Sync`) | pilots 2, 4 | 689 | 163 | 15 | 16 | 32 | 12 | 0 |
| Long delays, leader-aimed faults (6 s workload) | pilot 3 | 1065 | 613 | 36 | 41 | 58 | 6 | 4 |

Leader-aimed faults made R1–R5 easier and R6 harder; the longer workload and
shifting partitions made R5 and R6 much easier. R7 is rare by nature:
the restarted leader must win a later term while one of its old messages is
still in flight, then be cut off in a minority while the majority commits a
write, and a client must read from it while its poisoned acknowledgments
still cover its current round (every read starts a new round, so that
window is a second or two). Fault settings hardly move it: across a sweep of
delay rates, delay lengths, partition lengths and leader bias it stayed at
0.1–0.2% of seeds.

Candidates tried and dropped because DST never caught them in 2,000 seeds:

- **Vote not persisted before replying:** needs a crash between the vote and the next write, plus a split election.
- **Commit of earlier-term entries by counting ("Figure 8"):** the no-op that each new leader appends closes the window.
- **Follower commit from `min(leaderCommit, lastIndex)`:** needs a leader commit beyond the batch the follower matched.

All three are real bugs. They need more targeted fault schedules to surface.
They were tried before leader-aimed faults existed; worth re-testing.

R8 (the election timer) was found by two pilot-4 agents. With random faults
it could not be told apart from its fix (both passed 20,000 seeds with a
3 s liveness window); a targeted fault, the shifting partition, made it
reachable. See the experiment README.
