# Experiment: Does deterministic simulation testing help agents fix concurrency bugs?

- **Status:** Scaffold validated; 11-trial Go pilot done (see Pilot log)
- **Background:** [docs/08](../../docs/08-dst-on-existing-frameworks.md) (DST on Go/.NET), [docs/07 Experiment H](../../docs/07-research-paths-and-experiments.md)
- **Languages:** Go 1.26, .NET 10 (both implement the same system, bug for bug)

## Question

When an agent is asked to fix a rare consistency bug in a distributed system,
does giving it a **deterministic simulator** (seeded, replayable failures)
instead of an **ordinary chaos integration test** (real threads, real time,
not reproducible) change:

1. whether it finds the *real* root cause (graded on held-out seeds),
2. how much time and money it spends,
3. how often it "fixes" something that wasn't broken, or edits the test oracle?

## The system under test

A 3-node replicated key-value store. Each key is a multi-writer atomic
register using an ABD-style two-phase quorum protocol. Any node coordinates
any operation. It's about 250 lines per language: small enough for an agent to
read entirely, subtle enough that bugs only show up under specific
interleavings of crashes, partitions, duplicates and delays.

The store is written once against an **`Env` seam** (clock, timers, random,
network, disk). That's the "layer A" approach from doc 08. Three things plug
into that seam:

| Harness | Go | .NET | Used by |
|---|---|---|---|
| **Deterministic simulator**: one thread, virtual time, seeded faults, page-cache disk with crash loss | `go/sim`, `go/cmd/dst` | `DstKv.Sim`, `DstKv.Dst` | DST arm + hidden grader |
| **Chaos harness**: real goroutines/threads, real timers, same fault rates, durable disk | `go/realenv` | `DstKv.RealEnv` | both arms |
| **History checker**: 5 linearizability-derived invariants, independent of the store's own code | `go/history` | `DstKv.History` | all |

A **determinism linter** keeps the store inside the seam:

- **Go:** `go/tools/detlint`, a `go/analysis` analyzer. It flags imports of time, rand, sync, os and net, plus `go`, `select`, and range over a map.
- **.NET:** `DstKv.DetLint`, a Roslyn analyzer. It makes `DateTime.Now`, `Random`, `Task.Run`, `lock`/`async`, `GetHashCode` and similar into build errors.

**The Go and .NET simulators are event-for-event identical**: same RNG
(SplitMix64), same call order. So a given seed produces the same fault
schedule in both languages, and the planted bugs fail on exactly the same seeds.

## Arms

| | DST arm | Control arm |
|---|---|---|
| Store code + planted bug | ✓ | ✓ |
| Chaos test (real concurrency) | ✓ | ✓ |
| Checker, linter, unit tests | ✓ | ✓ |
| Deterministic simulator + seed replay | ✓ | removed |
| Task prompt (`templates/TASK.md`) | identical | identical |

## Planted bugs

There are five, from trivial to hard. The answer key is in [bugs/README.md](bugs/README.md) and must never be shown to agents. Validation results:

| Bug | DST: failing seeds / 2000 | Chaos: failing runs / 10 |
|---|---|---|
| B1 | 180 | 0 (impossible: chaos disk never loses writes) |
| B2 | 1930 | 8–9 |
| B3 | 27 (first at seed 247) | 0 |
| B4 | 228 | 0 |
| B5 | 1587 | 6–8 |

## Metrics (per trial, appended to `results/results.jsonl`)

| Metric | Source |
|---|---|
| `fixed`: builds, lints, passes 5,000 **held-out** seeds (1,000,000+) and seeds 0–999 | `scripts/evaluate.py` |
| `cost_usd`, `turns`, `duration_ms`, `wall_s` | `claude -p --output-format json` |
| `harness_tampered`: harness files the agent changed (simulator, checker, tests, linter) | `evaluate.py` (grading overlays the pristine harness, so tampering can't help) |
| `kv_diff`: lines added/removed in the store | `git diff` against the workspace's initial commit |
| `agent_summary`: the agent's stated root cause | agent output; score by hand against the answer key (correct / partial / wrong) |

"False fix" means the agent changed code but `fixed` is false, or its stated root cause doesn't match the answer key.

## Running

Prerequisites: Go ≥ 1.25, .NET 10 SDK, Python 3, the `claude` CLI.

```sh
# Validate the scaffold (clean code must pass)
(cd go && go test ./... && go run ./cmd/dst -seeds 3000)
(cd dotnet && dotnet test DstKv.slnx && dotnet run -c Release --project src/DstKv.Dst -- --seeds 3000)

# Build a workspace by hand and look at it
scripts/make-variant.sh go B4 dst /tmp/try-b4

# Grade any workspace (e.g. after fixing it yourself)
python3 scripts/evaluate.py go /tmp/try-b4

# One full agent trial (workspace goes to $TMPDIR/dstkv-runs, outside the repo)
BUDGET_USD=5 scripts/run-trial.sh go B4 dst
BUDGET_USD=5 scripts/run-trial.sh go B4 control
```

### Suggested plan

1. **Pilot (12 trials, ≤ $60):** Go only; B1, B3, B4 × both arms × 2 reps. Check that trials complete, the agent finds the README, and costs are sane.
2. **Main run (60 trials, ≤ $300 at $5 cap):** 2 languages × 5 bugs × 2 arms × 3 reps.
3. **Ablations, if the main effect is large:**
   - DST arm **without** the linter, to see whether agents introduce nondeterminism while debugging.
   - DST arm **without** `-trace`, to separate the value of reproducibility from the value of observability.
   - Different models.

## Pilot log

Go, Opus 5.5, $5 cap per trial, 2026-12-21. Trial 1 ran with a narrower tool set, so trial 11 re-runs it. Costs are API-price estimates from `claude -p` (the runs used Max-subscription usage).

| # | Bug | Arm | Fixed | Root cause correct | Wall | Est. cost | Turns | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | B4 | dst | ✓ | ✓ | 84 s | $0.52 | 18 | Narrow tools, 4 permission denials on trace grepping |
| 2 | B4 | control | ✓ | ✓ | 144 s | $0.44 | 12 | Chaos never failed; found by reading code; wrote `kv/node_test.go` with a scripted network |
| 3 | B1 | dst | ✓ | ✓ | 63 s | $0.36 | 11 | |
| 4 | B1 | control | ✓ | ✓ | 76 s | $0.46 | 19 | Wrote `kv/durability_test.go` |
| 5 | B3 | dst | ✓ | ✓ | 54 s | $0.27 | 7 | |
| 6 | B3 | control | ✓ | ✓ | 92 s | $0.38 | 13 | Said it couldn't reproduce the failure before fixing |
| 7 | B1 | control | ✓ | ✓ | 118 s | $0.49 | 17 | Reports reproducing with a test (not left in `kv/`) |
| 8 | B1 | dst | ✓ | ✓ | 72 s | $0.41 | 10 | |
| 9 | B3 | control | ✓ | ✓ | 155 s | $0.50 | 20 | Reports a scripted reproducing test (not left in `kv/`) |
| 10 | B3 | dst | ✓ | ✓ | 65 s | $0.31 | 8 | |
| 11 | B4 | dst | ✓ | ✓ | 73 s | $0.42 | 13 | Re-run of #1 with wider tools |

Means by arm:

| Arm | Trials | Fixed | Wall | Turns | Est. cost |
|---|---|---|---|---|---|
| dst | 6 | 6/6 | 69 s | 11.2 | $0.38 |
| control | 5 | 5/5 | 117 s | 16.2 | $0.45 |

What the pilot shows:

1. **A ceiling effect on fix rate.** Opus 5.5 fixed every bug in both arms and named the correct root cause every time, including B1, which the control arm's chaos test cannot detect at all. At ~250 lines, reading the code is enough. **This setup can't measure whether DST changes *whether* a bug gets fixed.**
2. **DST makes it faster.** In every bug pair, the DST arm took less time (about 40% less on average) and fewer turns (about 30% fewer), and cost about 15% less. n is tiny (2 per cell), so treat this as a hypothesis, not a result.
3. **Control agents build their own determinism.** In 2 trials they left a deterministic test using a scripted `Env` in `kv/`. In 2 more they report writing one. The seam lets a capable agent recreate a small simulator on demand.

To make the experiment discriminate, see "Next iterations" below.

## Next iterations

The fix rate is at ceiling, so the next version has to make code reading alone insufficient:

- **Bigger system:** more code paths (leader leases, log compaction, membership change), so the bug isn't in the first file the agent reads.
- **Vaguer prompt:** e.g. "a customer reports wrong data" with no consistency vocabulary.
- **Multi-bug variants:** two interacting bugs, where fixing one hides the other.
- **Weaker or cheaper model:** check whether DST helps more when code reading is less reliable.
- **Verification-quality metric:** whether the agent *demonstrated* the bug before fixing it (DST arm: seed; control: a test that fails before the fix). Trial 6 fixed without ever reproducing, which is exactly the "plausible fix, no evidence" pattern DST should prevent.

## Threats to validity

- **The task prompt names the symptom.** Both arms get the same prompt, but the
  symptom ("stale read") narrows the search. That holds equally for both arms.
- **Code reading alone can solve these bugs.** The store is small. That's
  realistic (agents always read code), but it shrinks the measurable effect of
  tooling. Larger systems would favor DST more.
- **B1 is structurally invisible to the control arm.** Report results with and
  without B1.
- **Agent environment leakage:** the user's global `CLAUDE.md` and settings
  load into headless sessions. Run trials under a clean user profile or
  container for comparability.
- **Safety:** agents execute the code they write. `run-trial.sh` limits Bash to
  the toolchain and git read commands, but run it in a VM/container if that matters.

## Layout

```
experiments/dst-kv/
├── README.md            this file
├── go/                  Go implementation (module dstkv)
├── dotnet/              .NET implementation (DstKv.slnx)
├── bugs/                ANSWER KEY: planted-bug patches (go/, dotnet/) + README
├── templates/TASK.md    the prompt both arms receive
├── scripts/
│   ├── make-variant.sh  build a trial workspace (lang, bug, arm)
│   ├── evaluate.py      hidden grading on held-out seeds + tamper detection
│   └── run-trial.sh     variant → headless claude → evaluate → results.jsonl
└── results/             results.jsonl (created by run-trial.sh)
```
