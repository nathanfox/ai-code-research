# 08: Deterministic Simulation Testing on Existing Frameworks (Go, .NET)

- **Question:** Can deterministic simulation testing (DST) be built *on top of* mainstream frameworks like Go and .NET, without a custom language or a hypervisor like Antithesis?
- **Short answer:** Yes. There are three layers you can work at, and both ecosystems have tooling at each one. The practical recipe is **seams in the code + a controlled scheduler + an analyzer that enforces the seams**. That last part matters a lot when agents write the code.

---

## 1. What DST requires

A test is a deterministic simulation if, given a **seed**, it produces the exact same execution every time. That means controlling every source of nondeterminism:

| Source | Examples | Typical control |
|---|---|---|
| **Time** | `time.Now`, `DateTime.UtcNow`, timers, timeouts | Virtual clock that only advances when the simulator says so |
| **Randomness** | `math/rand`, `Random`, UUIDs | Seeded RNG derived from the master seed |
| **Scheduling** | goroutines, thread pool, `Task.Run`, async continuations | Single-threaded executor that picks the next runnable task using the seeded RNG |
| **Network** | sockets, HTTP, gRPC | In-memory simulated network with injectable delay, drop, reorder, partition |
| **Disk** | files, fsync, databases | Simulated storage with injectable torn writes, fsync loss, crashes |
| **Runtime-internal** | Go map iteration order and `select` choice; .NET per-process string hash randomization | Avoid relying on them, or run on a runtime that pins them |

On top of control you add **fault injection** (crashes, partitions, slow disks) and **invariant checks**, then run thousands of seeds. Any failing seed replays exactly. Background: [Martin Fowler, "Deterministic Simulation Testing"](https://martinfowler.com/articles/deterministic-simulation-testing.html).

---

## 2. Three layers to build at

| Layer | How it works | Pros | Cons |
|---|---|---|---|
| **A. Seams (library-level)** | Code depends on interfaces (`Clock`, `Network`, `Storage`, `Rand`); tests inject simulated versions and drive a single-threaded event loop. This is the FoundationDB/TigerBeetle style | Works in any language, fully deterministic, fast | Requires discipline; third-party libraries bypass the seams |
| **B. Runtime interception** | Replace the runtime's concurrency/time primitives with controlled ones (source translation, IL rewriting, test-only runtime hooks) | Works on less-modified code | Tied to runtime internals; can break on upgrades |
| **C. Below the runtime** | Run the program on a deterministic substrate: a Wasm runtime with a seeded clock/RNG and a single thread, or a deterministic hypervisor (Antithesis) | No code changes; catches anything | Heavier; Wasm limits I/O and threads; hypervisors are commercial |

Most real setups mix layers: A for the system's own components, plus B or C to cover the parts you can't refactor.

---

## 3. Go

### 3.1 `testing/synctest` (standard library, GA in Go 1.25)

- `synctest.Test(t, func(t *testing.T){...})` runs code in a **bubble** with a **fake clock** (starting 2000-01-01 UTC) that only advances when every goroutine in the bubble is **durably blocked**.
- `synctest.Wait()` blocks until the bubble is quiescent. Deadlocks inside the bubble fail the test.
- Network I/O doesn't count as durably blocked, so the docs tell you to use in-process connections such as `net.Pipe()`.
- Sources: [Go blog: Testing Time](https://go.dev/blog/testing-time), [pkg docs](https://pkg.go.dev/testing/synctest)

**What it gives you:** deterministic *time* and quiescence detection, which kills most timeout-based flakiness.
**What it doesn't:** control over *goroutine interleaving*. Goroutines still run in parallel on the real scheduler, so ordering bugs aren't explored by seed. And there's no simulated network or disk. It's a building block, not full DST.

### 3.2 gosim (source translation, full DST)

- Source-translates Go so that concurrency primitives, OS calls, and nondeterministic code use its own runtime. It provides FoundationDB-style simulation with a simulated network, disk, and machine crashes. ([golang-nuts announcement](https://groups.google.com/g/golang-nuts/c/XBB7Nzvqvhs))
- Caveat: the original author noted difficulties with Go 1.24/1.25. Forks such as [neria-cloud/gosim](https://pkg.go.dev/github.com/neria-cloud/gosim) claim Go 1.25/1.26 support. Expect to pin Go versions.

### 3.3 Go → WebAssembly on a deterministic runtime (Polar Signals)

- Compile with `GOOS=wasip1 GOARCH=wasm` and run in a Wasm runtime (they used wazero). That forces **a single OS thread** and **no non-cooperative preemption**; the host supplies a seeded clock and RNG.
- "(Mostly) deterministic", but it found **3 data-loss and 2 data-duplication bugs** in FrostDB's integration tests. ([Polar Signals write-up](https://grpcbin.polarsignals.com/blog/posts/2024/05/28/mostly-dst-in-go))
- This is layer C with free tooling, and it connects directly to the Wasm runtime thesis in [04](04-runtime-hosting-portability.md).

### 3.4 Go recipe

1. **Seams:** define `Clock`, `Rand`, `Dialer/Listener`, and `FS` interfaces. Production uses the real ones; simulation uses in-memory ones.
2. **Unit and component level:** wrap tests in `synctest.Test` so time is fake and quiescence is detectable.
3. **System level:** either (a) a hand-written single-goroutine event-loop simulator for your own components, or (b) compile the system to `wasip1` and run it under a seeded Wasm host, or (c) gosim if you can pin the Go version.
4. **Enforce seams with a linter:** a `go vet` analyzer or golangci-lint `forbidigo` rule banning `time.Now`, `time.Sleep`, `math/rand`, raw `net.Dial`, and bare `go` statements outside an allowlisted package.
5. **Avoid runtime nondeterminism in logic:** never depend on map iteration order or multi-ready `select` order.

---

## 4. .NET

### 4.1 `TimeProvider` + `FakeTimeProvider` (built in since .NET 8)

- `TimeProvider` is the standard seam for time and timers. `FakeTimeProvider` (`Microsoft.Extensions.TimeProvider.Testing`) lets tests advance time manually without waiting. ([Microsoft docs](https://learn.microsoft.com/en-us/dotnet/core/extensions/timeprovider-testing))
- Like `synctest`, it fixes time, not scheduling.

### 4.2 Microsoft Coyote (controlled concurrency testing)

- Microsoft Research's tool for **systematically exploring interleavings of async/Task-based C# code**. It finds deep safety and liveness bugs and **reproduces them deterministically**. Used by Azure teams and as a testing backend for the P language. ([project page](https://www.microsoft.com/en-us/research/project/coyote/), [paper](https://www.microsoft.com/en-us/research/uploads/prod/2023/04/978-3-031-30820-8_26.pdf))
- Can rewrite compiled assemblies (`coyote rewrite`) so ordinary `Task` code runs under its controlled scheduler. That's layer B. It also has an actor model for building systems that are simulation-friendly from the start.
- Status (checked 2026-12-26): active. [v1.8.0](https://github.com/microsoft/coyote/releases) came out on 2026-12-15, with rewriting hosts for .NET 8, 10 and 11.

### 4.3 Causalia (newer, full DST library)

- A NuGet package (v2.3.0) for DST of concurrent and distributed .NET code, with adapters for HTTP, gRPC, storage, EF Core, Kafka, RabbitMQ, Azure Service Bus, Dapr, and Reqnroll. It simulates network faults and failed commits, but not lost `fsync` or torn writes, as far as its docs show ([comparison](../keel/12-toolkit-evaluation.md#net)). ([NuGet](https://www.nuget.org/packages/Causalia))
- Recommends keeping production code independent of the library by using standard seams (`TimeProvider`, `CancellationToken`, narrow storage/messaging/HTTP interfaces), with simulated adapters in the test project.
- Ships **Roslyn analyzers** that enforce determinism inside simulation boundaries, e.g. CAU1001 (use virtual time), CAU1003 (no uncontrolled `Task.Run`), CAU1006 (keep awaits on the deterministic scheduler).
- Caveat: the only sources are its own docs, with no independent reviews found. Evaluate before relying on it.

### 4.4 .NET recipe

1. **Seams:** `TimeProvider`, an injected `Random` (or seeded factory), and narrow interfaces for network and storage.
2. **Deterministic scheduler:** run the simulation on a single-threaded custom `TaskScheduler` and `SynchronizationContext` that picks the next continuation using the seeded RNG. Alternatively let Coyote or Causalia provide it.
3. **Concurrency exploration:** use Coyote's `TestingEngine` to run many interleavings of the same test.
4. **Enforce with analyzers:** Causalia's, or custom Roslyn analyzers / BannedApiAnalyzers banning `DateTime.Now`, `Task.Run`, `Thread`, `new Random()`, and raw `HttpClient` inside simulated code.
5. **Watch runtime traps:** `string.GetHashCode()` is randomized per process, so never let hash codes drive behavior (sharding, ordering, IDs). `Dictionary`/`HashSet` enumeration order follows insertion and removal history rather than hash values, so it is stable run to run, but that's undocumented; sort when order matters. Also watch finalizers and thread-pool starvation heuristics.

---

## 5. Why this matters for agents

DST is unusually well suited to agent workflows:

- **No flaky failures.** An agent can't tell "my change broke it" from "timing". With DST every failure is real and replayable (see [03 §2.5](03-testing-as-agent-feedback-loop.md)).
- **Seed = bug report.** "Seed 0x3f2a fails invariant `no_lost_writes` at step 4,812" plus a trace is a precise, compact prompt.
- **Analyzers keep agents honest.** Agents will happily write `time.Now()` or `Task.Run` and break determinism. A lint that bans them outside the boundary turns that into a compile-time error the agent fixes right away. **The analyzer is the most important piece of the stack for agent-written code.**
- **Agents can write the simulators.** Simulated network and disk adapters are well-specified, boring code, which is exactly what agents do well. The hard human part is choosing the **invariants**.

### Experiment scaffold

This experiment is now built: [experiments/dst-kv](../experiments/dst-kv/README.md). It contains:

- A 3-node ABD-style replicated register in **both Go and .NET**, written against an `Env` seam.
- An event-for-event identical deterministic simulator in each language.
- A real-concurrency chaos harness (the control arm).
- Determinism analyzers (`go/analysis` and Roslyn).
- Five planted bugs, with a hidden grader that uses held-out seeds.

Validation results:

- DST catches all five bugs.
- The chaos harness catches only the two easiest (B2 and B5).
- One bug (ack-before-fsync) is invisible to the chaos harness by construction.
