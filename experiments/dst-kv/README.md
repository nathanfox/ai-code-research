# Experiment: Does deterministic simulation testing help agents fix concurrency bugs?

- **Status:** Scaffold validated; two Go pilots done, 23 trials (see Pilot log)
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

### Pilot 2: vague prompt + "demonstrated before fixing" (12 trials)

Same setup, but with `TASK_TEMPLATE=vague` ([templates/TASK-vague.md](templates/TASK-vague.md)): a support ticket saying data "isn't right" after an incident, with no consistency vocabulary and no assertion that there is a bug. Full transcripts were captured (`stream-json`), and two new metrics were added:

- `demonstrated_before_fix`: from the transcript, whether program output showed a real violation (simulator failure or a compiling, failing test) before the first edit to store code. Heuristic, so it was spot-checked by hand against three control transcripts. (2026-12-22: the analyzer now matches violation reports line by line and skips lines that look like Go or C# source or docs, after a false positive in dst-raft on printed test source. Re-running it gives the same result for all 12 pilot 2 trials.)
- `repro_test` (Go): whether a test the agent left in `kv/` fails on the original buggy code and passes on the fix.

| Arm | Trials | Fixed | Root cause correct | Demonstrated before fix | How | Left a reproducing test | Wall | Turns | Est. cost |
|---|---|---|---|---|---|---|---|---|---|
| dst | 6 | 6/6 | 6/6 | **6/6** | simulator, always at tool call 3 | 0/6 | 81 s | 12.2 | $0.40 |
| control | 6 | 6/6 | 6/6 | **4/6** | own scripted test, at tool call 6 | **6/6** | 127 s | 13.0 | $0.46 |

What pilot 2 adds:

1. **The vague prompt didn't make the task harder for Opus 5.5.** It still found and fixed every bug, and every agent concluded on its own that there was a bug.
2. **DST agents always look before they fix.** They ran the simulator first, saw concrete failing seeds and traces, and then edited. Two control agents fixed the bug before reproducing it and wrote the test afterwards. They were right, but they acted on code reading, not evidence.
3. **Different verification artifacts.** Control agents left a permanent regression test in all 6 trials (all verified to fail on the original code). DST agents left none, since the simulator was their test. A full workflow probably wants both: DST to find the bug, and a pinned regression test (or a pinned seed) to keep it fixed.
4. **The speed gap held:** DST trials took about 36% less time. Turns were similar under the vague prompt (12.2 vs 13.0).

Harness issue (fixed after pilot 2, see Isolation under Threats to validity): agents hit permission denials trying to write scratch files outside the workspace or run `python3`/`git stash`/env-prefixed commands (0–7 per trial, in both arms).

### Why the DST arm was faster

Computed from each trial's `agent.json` (`duration_ms`, `duration_api_ms`, token usage) and, for pilot 2, from the full transcripts. "Waiting on tools" is `duration_ms − duration_api_ms`: time spent running commands rather than generating.

| Mean per trial | Control | DST | Gap |
|---|---|---|---|
| **Pilot 1 (specific prompt)**: wall time | 116 s | 67 s | −49 s |
| ↳ model generating (API time) | 59 s | 38 s | −21 s |
| ↳ waiting on tools | 57 s | 29 s | −28 s |
| **Pilot 2 (vague prompt)**: wall time | 126 s | 79 s | −46 s |
| ↳ model generating (API time) | 73 s | 50 s | −22 s |
| ↳ waiting on tools | 53 s | 29 s | −24 s |
| Output tokens written | ~6,300 | ~3,600 | −43% |
| Input tokens read (mostly cache reads) | ~450–510k | ~460–530k | about the same |
| Tool output read (pilot 2) | ~20 KB | ~21 KB | about the same |
| Test files written in `kv/` (pilot 2) | 1.0 | 0 | |
| Simulator runs (pilot 2) | 0 | ~6 | |
| Chaos-test runs (pilot 2, approximate count) | ~24 | ~6 | |
| Turns | 16.2 / 13.0 | 11.2 / 12.2 | −5 / −1 |

Two mechanisms explain the gap, about half each:

1. **Reproduction is free with DST and expensive without it (the model-time half).** A DST agent gets a failing seed, the broken invariant and a full trace from one command, usually its 3rd tool call. A control agent has to build that reproduction itself: the chaos test never fails, so it writes its own deterministic test with a hand-scripted network. The extra ~2,700 output tokens per trial are mostly that test, and output generation is the slow part of model time.
2. **Simulated time is nearly free; real time isn't (the tool-time half).** The simulator covers thousands of simulated seconds in under a second. Each chaos run takes 3 real seconds, and control agents ran about two dozen per trial because nothing failed.

What is **not** the reason: DST agents did not read less. Input tokens and tool-output volume were about equal. DST agents read traces where control agents read harness code.

Consequences:

- **Turns aren't a reliable difference** (−5 in pilot 1, −1 in pilot 2). Control agents do more work per turn (long test files), not more turns.
- **Cost fell much less than time** (~15% vs ~40%). Cost is dominated by input tokens, re-reading cached context every turn, which were about equal. The savings were in output tokens and tool wait.
- **Prediction for [dst-raft](../dst-raft/README.md):** both mechanisms should grow with system size. A hand-scripted reproduction of a 5-server Raft interleaving is far harder than one for a 3-node register, and for R3–R5 the chaos test essentially never fails.

Caveat: 5–6 trials per arm per pilot, one small system.

## Next iterations

The fix rate is at ceiling, so the next version has to make code reading alone insufficient:

- **Bigger system:** more code paths (leader leases, log compaction, membership change), so the bug isn't in the first file the agent reads.
- **Multi-bug variants:** two interacting bugs, where fixing one hides the other.
- **Weaker or cheaper model:** check whether DST helps more when code reading is less reliable.
- ~~**Vaguer prompt**~~ and ~~**verification-quality metric**~~: done in pilot 2.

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
- **Isolation (from 2026-12-21, after pilot 2):** trial agents run in Claude Code's OS-level Bash sandbox, configured per trial by `scripts/trial-settings.py` via `--settings`:
  - **Allowed:** any shell command, with no permission prompts and no unsandboxed fallback.
  - **Writes:** only the workspace, the sandbox TMPDIR and the Go/NuGet caches.
  - **Network:** package registries only.
  - **Reads blocked**, for both Bash and the Read/Edit tools: the repo (answer key, results), Claude session data, and earlier trials' folders.
  - **Finished runs** move into `results/runs/` (git-ignored) inside the repo.
  - **Verified** with a smoke test: 0 permission denials, and the answer key, session data, network and home-folder writes all blocked.
  - **Limits:** the docs say the sandbox is not a hard security boundary, and reads elsewhere in the home folder are still allowed. Use a VM or container for untrusted code.
  - **Comparability:** pilots 1–2 ran before the sandbox, with an allowlist and 0–7 denials per trial.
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
