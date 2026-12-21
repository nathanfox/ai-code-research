# DstKv (.NET)

A small replicated key-value store: 3 nodes, any node can coordinate a client
operation, and every key is a multi-writer atomic register replicated with a
two-phase majority-quorum protocol (ABD-style). The guarantee is
**linearizability**: once a put is acknowledged, every later get returns that
value or a newer one, even while nodes crash and restart and the network
delays, drops, duplicates and partitions messages.

## Layout

| Path | What it is |
|---|---|
| `src/DstKv.Kv/` | **The store.** `Node.cs` (protocol), `Messages.cs` (wire types, timestamps), `Env.cs` (the `IEnv` and `IDisk` interfaces) |
| `src/DstKv.History/` | Records client operations and checks them for consistency violations |
| `src/DstKv.RealEnv/` | Runs the store on real threads and timers with fault injection (chaos test) |
<!-- arm:dst -->
| `src/DstKv.Sim/` | Deterministic simulator: the whole cluster on one thread with a virtual clock, seeded faults, simulated disks |
| `src/DstKv.Dst/` | Runs the simulator over many seeds; replays a single seed with a full trace |
<!-- /arm:dst -->
| `src/DstKv.DetLint/` | Roslyn analyzer that keeps `DstKv.Kv` deterministic (violations are build errors `DET001`–`DET003`) |
| `tests/` | xUnit tests |

`DstKv.Kv` never touches time, randomness, threads/tasks, the OS or the network
directly. Everything goes through `IEnv`, so the same code runs on any
environment. `IDisk` has page-cache semantics: a `Write` survives a crash only
after `Sync`.

## Build and test

```sh
dotnet build DstKv.slnx    # also runs the determinism analyzer
dotnet test DstKv.slnx
```

<!-- arm:dst -->
## Deterministic simulation

```sh
dotnet run -c Release --project src/DstKv.Dst                          # seeds 0..999
dotnet run -c Release --project src/DstKv.Dst -- --seeds 5000          # more seeds
dotnet run -c Release --project src/DstKv.Dst -- --seed 42 --trace     # replay one seed, full trace
```

A seed determines everything: message delays, drops, duplicates, partitions,
crashes, disk write-back timing, and the random numbers nodes draw. The same
seed always produces the same run, so a failing seed is a reproducible bug.
The trace shows every message delivery, drop, crash, restart and client
operation, with virtual timestamps in milliseconds.

`dotnet test tests/DstKv.SimTests` runs 1000 seeds (`DST_SEEDS`, `DST_START` override).
<!-- /arm:dst -->

## Chaos test

```sh
dotnet test tests/DstKv.ChaosTests --logger "console;verbosity=detailed"   # 3s of real time (CHAOS_MS)
```

Runs the cluster on real threads with injected delays, drops, duplicates,
partitions and crash/restarts, then checks the recorded history. Runs are not
reproducible.

## Consistency checks (DstKv.History)

| Invariant | Meaning |
|---|---|
| `no-stale-read` | a get returns a timestamp ≥ every put acknowledged before it started |
| `monotonic-reads` | a get returns a timestamp ≥ every get that finished before it started |
| `write-order` | a put that starts after another put was acknowledged gets a larger timestamp |
| `valid-read` | a get returns a value some client actually wrote |
| `unique-timestamp` | one timestamp never maps to two different values |
