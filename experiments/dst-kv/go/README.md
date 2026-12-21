# dstkv (Go)

A small replicated key-value store: 3 nodes, any node can coordinate a client
operation, and every key is a multi-writer atomic register replicated with a
two-phase majority-quorum protocol (ABD-style). The guarantee is
**linearizability**: once a put is acknowledged, every later get returns that
value or a newer one, even while nodes crash and restart and the network
delays, drops, duplicates and partitions messages.

## Layout

| Path | What it is |
|---|---|
| `kv/` | **The store.** `node.go` (protocol), `messages.go` (wire types, timestamps), `env.go` (the `Env` and `Disk` interfaces) |
| `history/` | Records client operations and checks them for consistency violations |
| `realenv/` | Runs the store on real goroutines and timers with fault injection (chaos test) |
<!-- arm:dst -->
| `sim/` | Deterministic simulator: the whole cluster on one goroutine with a virtual clock, seeded faults, simulated disks |
| `cmd/dst/` | Runs the simulator over many seeds; replays a single seed with a full trace |
<!-- /arm:dst -->
| `tools/detlint/` | Linter that keeps `kv/` deterministic |

`kv` never touches time, randomness, goroutines, the OS or the network directly.
Everything goes through `kv.Env`, so the same code runs on any environment.
`Disk` has page-cache semantics: a `Write` survives a crash only after `Sync`.

## Build and test

```sh
go build ./...
<!-- arm:dst -->
go run ./tools/detlint/cmd -test=false ./kv/... ./sim/...   # determinism lint
<!-- /arm:dst -->
<!-- arm:control -->
go run ./tools/detlint/cmd -test=false ./kv/...   # determinism lint
<!-- /arm:control -->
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
crashes, disk write-back timing, and the random numbers nodes draw. The same
seed always produces the same run, so a failing seed is a reproducible bug.
The trace shows every message delivery, drop, crash, restart and client
operation, with virtual timestamps in milliseconds.

`go test ./sim` runs 1000 seeds (`DST_SEEDS`, `DST_START` override).
<!-- /arm:dst -->

## Chaos test

```sh
go test ./realenv -run TestChaos -count=5 -v   # each run: 3s of real time (CHAOS_MS)
```

Runs the cluster on real goroutines with injected delays, drops, duplicates,
partitions and crash/restarts, then checks the recorded history. Runs are not
reproducible.

## Consistency checks (history/)

| Invariant | Meaning |
|---|---|
| `no-stale-read` | a get returns a timestamp ≥ every put acknowledged before it started |
| `monotonic-reads` | a get returns a timestamp ≥ every get that finished before it started |
| `write-order` | a put that starts after another put was acknowledged gets a larger timestamp |
| `valid-read` | a get returns a value some client actually wrote |
| `unique-timestamp` | one timestamp never maps to two different values |
