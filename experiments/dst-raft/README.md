# Experiment: DST vs. chaos testing on a Raft-replicated store

- **Status:** Scaffold built and validated; no agent trials yet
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
| Deterministic simulator: one goroutine, virtual time; seeded delays, drops, duplicates, majority/minority partitions, crash/restart; page-cache disks that lose unsynced writes on crash; panics reported as violations | `go/sim`, `go/cmd/dst` | DST arm + hidden grader |
| Chaos harness: real goroutines and timers, same fault rates, durable disks | `go/realenv` | both arms |
| History checker: client histories plus protocol events reported through `Env.Observe` | `go/history` | all |

The simulator reuses dst-kv's SplitMix64 generator and page-cache disk model.
The determinism linter (`go/tools/detlint`) is the same.

Clean-code validation:

- **Simulator:** 5,000 seeds pass (1.5M client operations, about 9 s on 8 cores).
- **Chaos harness:** passes under `-race`.
- **Coverage, from one seed's trace:** 5 crashes, 3 partitions, 16 elections, 3 leader step-downs, 29 snapshots, 6 snapshot installs, about 180 drops and 260 partitioned messages.

## Planted bugs

The answer key is in [bugs/README.md](bugs/README.md); never show it to agents.

| Bug | File | DST: failing seeds / 2000 | Chaos: failing runs / 10 |
|---|---|---|---|
| R1 | `raft/replicate.go` | 703 | 4 |
| R2 | `server/server.go` | 167 | 1 |
| R3 | `kvsm/kvsm.go` | 21 (first at 237) | 0 |
| R4 | `raft/election.go` | 9 (first at 89) | 0 |
| R5 | `raft/raft.go` | 17 (first at 30) | 0 |

The DST arm can find every bug within the default 1,000 seeds. The control
arm's chaos test fails for R1 and sometimes R2, and essentially never for
R3–R5.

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

(none yet)
