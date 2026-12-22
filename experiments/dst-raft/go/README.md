# dstraft (Go)

A replicated key-value service: 5 servers keep a key-value map consistent
with the **Raft** consensus algorithm. It has leader election, log replication,
log compaction with snapshots, client sessions for exactly-once writes, and
linearizable reads using ReadIndex.

The service guarantees **linearizability**: once a put is acknowledged, every
later get returns that value or a newer one. It also guarantees that a put
takes effect exactly once even when clients retry. Both must hold while servers
crash and restart and the network delays, drops, duplicates and partitions
messages.

Clients send `api.Put` / `api.Get` to any server. Non-leaders answer
`api.NotLeader` with a hint. Clients retry an operation with the same
`(ClientID, Seq)` until they get an answer.

## Layout

| Path | What it is |
|---|---|
| `raft/` | **Consensus:** `raft.go` (state, dispatch, public API), `election.go`, `replicate.go`, `snapshot.go`, `read.go` (ReadIndex), `persist.go` (stable storage), `log.go` (in-memory log) |
| `kvsm/` | **State machine:** the replicated key-value map and client session table |
| `server/` | **Service:** handles client requests, proposes puts, applies committed entries, serves gets |
| `api/` | Client ↔ server messages |
| `env/` | The `Env` and `Disk` interfaces; the only way store code touches the outside world |
| `history/` | Records client operations and protocol events and checks them for violations |
| `realenv/` | Runs the cluster on real goroutines and timers with fault injection (chaos test) |
<!-- arm:dst -->
| `sim/` | Deterministic simulator: the whole cluster on one goroutine with a virtual clock, seeded faults, simulated disks |
| `cmd/dst/` | Runs the simulator over many seeds; replays a single seed with a full trace |
<!-- /arm:dst -->
| `tools/detlint/` | Linter that keeps the store code deterministic |

The store code (`raft`, `kvsm`, `server`, `api`, `env`) never touches time,
randomness, goroutines, the OS or the network directly. Everything goes
through `env.Env`, so the same code runs in any environment. `Disk` has
page-cache semantics: a `Write` survives a crash only after `Sync`.

## Build and test

```sh
go build ./...
go run ./tools/detlint/cmd -test=false ./raft/... ./kvsm/... ./server/... ./api/... ./env/...   # determinism lint
go test ./...
```

<!-- arm:dst -->
## Deterministic simulation

```sh
go run ./cmd/dst                       # seeds 0..999, stops at the first failure
go run ./cmd/dst -seeds 5000 -all      # more seeds, report every failing seed
go run ./cmd/dst -seed 42 -trace       # replay one seed and print the full trace
```

A seed determines everything: message delays, drops, duplicates, partitions,
crashes, disk write-back timing, and the random numbers servers draw. The same
seed always produces the same run, so a failing seed is a reproducible bug.
The trace shows every message delivery, drop, crash, restart, election,
snapshot and client operation, with virtual timestamps in milliseconds.

`go test ./sim` runs 1000 seeds (`DST_SEEDS`, `DST_START` override).
<!-- /arm:dst -->

## Chaos test

```sh
go test ./realenv -run TestChaos -count=5 -v   # each run: 6s of real time (CHAOS_MS)
```

Runs the cluster on real goroutines with injected delays, drops, duplicates,
partitions and crash/restarts, then checks the recorded history. Runs are not
reproducible.

## Checks (history/)

| Invariant | Meaning |
|---|---|
| `election-safety` | at most one server becomes leader per term |
| `state-machine-safety` | every server applies the same command at a given log index |
| `no-stale-read` | a get returns a version ≥ every put acknowledged before it started |
| `monotonic-reads` | a get returns a version ≥ every get that finished before it started |
| `write-order` | a put that starts after another put was acknowledged gets a larger version |
| `valid-read` | a get returns a value some client actually wrote |
| `exactly-once` | each put takes effect at one version |
| `unique-version` | one version holds one value |
| `liveness` | while a majority of servers is up and can reach each other, some operation completes in every 3-second window |

A put's *version* is the log index at which it took effect.
