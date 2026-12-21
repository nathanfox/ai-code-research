# Experiment: DST vs. chaos testing on a Raft-replicated store

- **Status:** Pilot 1 run (12 trials, 2026-12-21); every trial fixed its bug, so the ceiling from dst-kv persists
- **Predecessor:** [dst-kv](../dst-kv/README.md). Its 23 pilot trials hit a ceiling: Opus 5.5 fixed every bug in both arms by reading 250 lines of code.
- **Language:** Go 1.26 (no .NET port; dst-kv showed the two simulators can be made identical if needed)

## Why a bigger system

In dst-kv the whole store was one 250-line file, so reading the code was
enough, and DST only changed speed (about 40% faster) and process (always
reproducing before fixing). This experiment makes code reading alone
insufficient:

| | dst-kv | dst-raft |
|---|---|---|
| Store code | 1 package, 3 files, ~250 lines | 5 packages, 13 files, ~1,230 lines |
| Protocol | single-round ABD register | Raft: elections, replication, snapshots, ReadIndex, client sessions |
| Servers | 3 | 5 |
| Bugs | all in `kv/node.go` | each in a different file (`replicate.go`, `server.go`, `kvsm.go`, `election.go`, `raft.go`) |
| Bug comments | buggy code sometimes contradicted a comment | patches rewrite comments to match the bug |
| Checker | client invariants | client invariants + protocol invariants (election safety, state-machine safety) + exactly-once |
| Prompt | specific, then vague | vague support ticket only ([templates/TASK.md](templates/TASK.md)) |

## System

A key-value service on Raft. Every message, timer and disk write goes through
`env.Env`. Three harnesses plug into that seam:

| Harness | Path | Used by |
|---|---|---|
| Deterministic simulator: one goroutine, virtual time; seeded delays, drops, duplicates, majority/minority partitions, crash/restart; page-cache disks that lose unsynced writes on crash, write back in any order across keys, and can crash a server inside `Sync` with only part of its writes stored; panics reported as violations | `go/sim`, `go/cmd/dst` | DST arm + hidden grader |
| Chaos harness: real goroutines and timers, same fault rates, durable disks | `go/realenv` | both arms |
| History checker: client histories plus protocol events reported through `Env.Observe` | `go/history` | all |

The simulator reuses dst-kv's SplitMix64 generator and page-cache disk model.
The determinism linter (`go/tools/detlint`) is the same.

Clean-code validation:

- **Simulator:** 10,000 seeds pass (3.0M client operations, about 16 s on 8 cores). Half of all crashes happen inside the victim's next `Sync` (if it syncs within 300 ms), so a run has 1–2 of them.
- **Chaos harness:** passes under `-race`.
- **Coverage, from one seed's trace:** 5 crashes, 3 partitions, 16 elections, 3 leader step-downs, 29 snapshots, 6 snapshot installs, about 180 drops and 260 partitioned messages.

## Planted bugs

The answer key is in [bugs/README.md](bugs/README.md); never show it to agents.

| Bug | File | DST: failing seeds / 2000 | Chaos: failing runs / 10 |
|---|---|---|---|
| R1 | `raft/replicate.go` | 689 | 4 |
| R2 | `server/server.go` | 163 | 1 |
| R3 | `kvsm/kvsm.go` | 15 (first at 16) | 0 |
| R4 | `raft/election.go` | 16 (first at 14) | 0 |
| R5 | `raft/raft.go` | 32 (first at 18) | 0 |
| R6 | `raft/persist.go` | 12 (first at 126) | 0 (impossible: chaos disks are always durable) |

Measured with the current simulator (after the disk-model fix below). The DST
arm can find every bug within the default 1,000 seeds. The control arm's
chaos test fails for R1 and sometimes R2, essentially never for R3–R5, and
can never fail for R6.

## Running

Same scripts and metrics as dst-kv (see [dst-kv README](../dst-kv/README.md#metrics-per-trial-appended-to-resultsresultsjsonl)). Trials run in the same Claude Code sandbox.

```sh
(cd go && go test ./... && go run ./cmd/dst -seeds 3000)     # validate
scripts/make-variant.sh go R3 dst /tmp/try-r3                 # inspect a workspace
python3 scripts/evaluate.py go /tmp/try-r3                    # grade a workspace
MODEL=claude-opus-5-5 scripts/run-trial.sh go R3 dst          # one trial
MODEL=claude-opus-5-5 scripts/run-batch.sh go:R3:dst go:R3:control ...
```

Graded code: `raft/`, `kvsm/`, `server/`, `api/`, `env/`. Everything else is
harness, and the grader overlays a pristine copy of it.

## Pilot log

### Pilot 1: R3, R4, R5 × both arms × 2 repeats (2026-12-21)

- **Model:** Opus 5.5 (`claude-opus-5-5`), vague support-ticket prompt, $5 budget cap per trial
- **Isolation:** first trials run in the Claude Code sandbox; 0 permission denials, 0 harness edits
- **Order:** arms alternated within each bug, and flipped for the second repeat
- **Total cost:** $8.73 at API prices (drawn from Max usage), about 52 minutes
- **Simulator:** the version before the disk-model fix (in-order write-back, no crashes inside `Sync`); held-out grading used it too

Per trial (wall and API time in seconds; "shown first" means the agent ran
something that exhibited the bug before its first edit):

| Bug | Arm | Fixed | Shown first | Wall | API | Turns | Output tokens | Cost |
|---|---|---|---|---|---|---|---|---|
| R3 | DST | yes | simulator | 124 | 49 | 9 | 3,672 | $0.66 |
| R3 | DST | yes | simulator | 168 | 72 | 16 | 5,264 | $0.63 |
| R3 | control | yes | own test | 371 | 265 | 19 | 23,829 | $1.26 |
| R3 | control | yes | no | 154 | 93 | 11 | 7,699 | $0.62 |
| R4 | DST | yes | simulator | 134 | 63 | 12 | 4,970 | $0.53 |
| R4 | DST | yes | simulator | 181 | 48 | 9 | 3,891 | $0.48 |
| R4 | control | yes | no | 164 | 119 | 14 | 9,941 | $0.73 |
| R4 | control | yes | no | 197 | 133 | 20 | 11,802 | $0.87 |
| R5 | DST | yes | simulator | 213 | 87 | 16 | 5,987 | $0.77 |
| R5 | DST | yes | simulator | 137 | 70 | 15 | 5,314 | $0.67 |
| R5 | control | yes | own test | 170 | 129 | 17 | 10,824 | $0.80 |
| R5 | control | yes | chaos (1 of 5 runs) | 662 | 105 | 15 | 9,467 | $0.71 |

By arm (means unless marked):

| | DST (6) | Control (6) |
|---|---|---|
| Fixed (0 of 5,000 held-out seeds fail) | 6 | 6 |
| Bug shown before the first edit | 6 | 3 |
| Left a test that fails on the original code | 0 | 6 |
| Wall time, median / mean | 152 s / 160 s | 184 s / 286 s |
| API time | 65 s | 141 s |
| Time outside the model (tools, mostly), median | 85 s | 62 s |
| Output tokens | 4,850 | 12,260 |
| Turns | 12.8 | 16.0 |
| Cost | $0.62 | $0.83 |
| Lines changed in graded code | 8.0 | 12.2 |
| Harness runs: simulator / chaos / other tests | 25 / 2 / 0 | 0 / 22 / 18 |

Findings:

- **The ceiling held.** Five times the code, bugs in five files and comments rewritten to match the bugs were not enough: every control agent fixed its bug with the correct root cause, and each fix matches the answer key. R4 (the up-to-date check) and R3 (sessions in the snapshot) were found by reading in 3 of 4 control trials. Both are textbook Raft rules, which Opus 5.5 knows; the bugs that fail on 9–21 of 2,000 seeds are rare to trigger but easy to recognize.
- **DST changes process, as in dst-kv.** DST agents always ran the simulator first and saw the violation before editing (6 of 6). Control agents either read the code and fixed it (3), wrote a reproducing test first (2), or got one lucky chaos failure (1; a later 40-run baseline on the original code had 0 failures). Every control agent left a test behind that fails on the original code; no DST agent did, since the failing seed is the reproduction.
- **The speed gap moved from tools to the model.** In dst-kv the DST arm saved time in both places. Here DST agents spent *more* time in tools (a 2,000-seed simulator run takes several seconds, and they ran it 25 times), but control agents wrote 2.5× the output tokens (reasoning about interleavings and writing tests) and so used twice the API time. The dst-kv prediction was half right: the cost of a hand-made reproduction grew; the simulated-versus-real-time saving did not.
- **Chaos time dominates the outliers.** The 662 s control trial spent about 9 minutes in two 40-run chaos loops (6 s each) that never failed. Wall-time means are driven by such loops; medians differ by about 17%.
- **Cost fell 25% with DST**, slightly more than in dst-kv (about 15%), because output tokens are the expensive part.

A gap in the simulator, found by the agents: four agents (1 DST, 3 control,
across R3, R4 and R5) added a `Disk().Sync()` in `raft/persist.go` before
writing the state that refers to a new snapshot. They are right. `env.Disk`
promises durability only after `Sync`, and real filesystems do not keep write
order across files, so a crash can leave the compacted state on disk without
the snapshot, and the restarted server has a gap in its log. The simulator's
page cache flushes writes strictly in order, so it can never produce that
crash and no seed fails. The simulated disk is stronger than its contract.
This is the risk of DST in one example: it only finds bugs the model can
produce. The agents found this by reading the contract, not by testing.

Pipeline fix: an agent that runs a command in the background ends its turn
and is woken when the command finishes, which emits a second `result` event.
`run-trial.sh` kept only the last one, so one trial (R3 DST, repeat 2)
recorded 2 turns instead of 16. Turns, duration and output tokens are now
summed over all result events (fixed in both dst-raft and dst-kv; no dst-kv
run was affected), and this pilot's rows were recomputed from the transcripts.

### Next iterations

- **Fix the disk model and the code: done.** See below.
- **Bugs that are hard to recognize by reading.** Every bug so far violates a rule found in the Raft paper or a well-known fix. Candidates: off-by-one in the snapshot/log boundary, a batching or flow-control bug, a ReadIndex race involving leadership transfer, a session-expiry interaction. The test is whether a control agent reading the code fails within budget.
- **R1 and R2** were not run (chaos catches them, so they are the control arm's best case); run them to complete the matrix.
- **Pilot 2 on R6.** The first bug the control arm's harness cannot reproduce at all. Four of twelve pilot-1 agents spotted it unprompted by reading the `Disk` contract, so reading may still win; the question is whether DST agents find it faster or more reliably.

### Disk-model fix (2026-12-21)

Making write-back unordered across keys was not enough on its own: the clean
code still passed 5,000 seeds, because `persistSnapshot` writes both keys and
syncs within one simulator event, so nothing is ever pending when a crash
event runs. The dangerous moment on real hardware is a power loss *during*
`fsync`, when the device has stored some writes and not others. The
simulator now models that:

- **Write-back:** each unsynced write reaches the durable store on its own random delay. A later write to the same key supersedes earlier ones; writes to different keys can land in either order.
- **Crash inside `Sync`:** half of all crashes are deferred to the victim's next `Sync` (within 300 ms; otherwise it crashes normally). That `Sync` stores each pending write with probability ½, in order, then the server dies and its handler is unwound (a `crashSignal` panic absorbed by the event loop; other panics still count as violations).

With that, the clean code failed on seed 126: server 0 crashed while syncing
two writes, the compacted state was stored and the snapshot lost, and the
restarted server panicked on the gap in its log. Adding `Sync` after the
snapshot write fixed it (10,000 seeds pass), and removing it again is R6.
The same seed replays to the same trace hash, and the existing determinism
test still passes.
