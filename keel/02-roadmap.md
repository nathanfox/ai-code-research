# 02: Roadmap

- **Status (2027-01-01):** ended during stage 1. The language question is [closed](11-conclusion.md), and the remaining stages and experiments aren't planned. Kept as a record
- **Purpose:** The stages for deciding whether Keel is worth building, with what each produces, roughly what it costs, and the result needed to go on
- **Principle:** cheapest question first (see [README](README.md)). Every stage ends in a written result, so stopping early still leaves something useful

Effort sizes are guesses: **S** is one or two working sessions with an agent, **M** is several, **L** is weeks. Trial costs are at API prices (drawn from Max usage) and are grounded in the dst experiments: a trial cost $0.35–$3.71, and a 6–12 trial pilot cost $3.39–$10.72 and took 25 minutes to 2 hours.

---

## Stage 0: Deterministic simulation (done)

- **Claim:** K1
- **Result:** supported. See [dst-raft](../experiments/dst-raft/README.md) and [01-hypotheses.md](01-hypotheses.md#k1-deterministic-replayable-tests-help-agents-supported).
- **Carried forward:** the trial harness (sandboxed `claude -p` runs, held-out grading, tamper checks, transcript analysis) and the lessons at the end of this doc.

## Stage 1: Profile experiments

Build a Keel profile on one host language, then test its features one at a time.

### Host language

**Decided (2026-12-23): TypeScript on Node.** The reasons it was recommended:

- **Keel's surface is TypeScript- and Rust-like** (docs/06 §2.1). Keel-lite can compile to TypeScript, so the stage 3 probe compares two languages on the *same runtime*, and the only difference is the language.
- **Its tooling covers most of the profile column in docs/06 §4.** That means strict mode, fast-check for properties, Stryker for mutation, and fake timers with a seeded RNG for determinism.
- **The type-constrained decoding paper evaluated TypeScript** (docs/01 §1.2), which matters if K8 is ever tested.

**What a single-threaded runtime rules out.** Node runs code on one thread, so a TypeScript profile can't test shared-memory concurrency bugs: data races, lock-ordering deadlocks, memory visibility, misuse of atomics. Worker threads with `SharedArrayBuffer` exist but are rare in real code. Any experiment about agents and threads stays in Go, which already has the dst simulator and trial harness. Nothing else in stage 1 is affected:

- **Async interleaving bugs remain.** Every `await` lets other work run, so check-then-act races, lost updates and out-of-order completions are all possible. The Raft bugs were of this kind (message ordering, delays, crashes, partitions), and the Go simulator itself ran everything on one goroutine with an event queue.
- **Simulation is easier.** Promise resolution order is fixed by the spec, and map and object iteration follow insertion order, unlike Go's random map order. What remains to control is `Date.now`, `Math.random`, timers, `crypto.randomUUID` and real I/O. Third-party libraries that call these directly are the main leak, which is the stage 2 audit's question.
- **A chaos-test baseline still works.** Real timers and real sockets between several Node processes make runs nondeterministic through timing. It lacks the thread-scheduling randomness Go adds, so it's somewhat weaker at stumbling on bugs.
- **Running many seeds needs a worker pool.** A simulator uses one core per seed.
- **It matches Keel's target.** Keel has no ambient threads (docs/06 §2.4) and targets Wasm components. The repo's notes on WASI 0.3 cover async, not shared-memory threads (docs/04).

The alternatives:
- **Go** would reuse the dst harness, but it has fewer mature options for contracts and properties.
- **Python** is what docs/07 suggests for Experiment B, and its tools are the most mature (Hypothesis, mutmut, CrossHair). But its distance from Keel's syntax would muddy the stage 3 comparison.

### The profile (`keel-ts`)

| Piece | What it is | Size |
|---|---|---|
| Strictness config | `tsconfig` strict, plus lint rules: no `any`, no `throw`, no ambient I/O imports outside capability modules | S |
| Small runtime library | `Result`, capability interfaces (clock, RNG, fs, net), a contract helper (`requires`/`ensures` as checked wrappers) | S |
| `keel check --json` | Wraps `tsc` and the linter. Each diagnostic becomes JSON with a location, a cause and a suggested fix where possible | S–M |
| `keel assure` | Runs coverage, Stryker, fast-check and tests, then writes one report with an assurance level per function | M |
| Oracle lock | Hashes the test and spec files, reports any change, and has a read-only mode for agent sessions | S |
| `keel harden` | Turns surviving mutants into one-at-a-time prompts | S |
| Friction log | A running file where every workaround, leak or broken guarantee gets an entry. This is the input to stage 2 | ongoing |

### Experiments, in order

| Order | docs/07 | Claim | Why this position | Pilot size and cost |
|---|---|---|---|---|
| 1 | C: oracle integrity | K2 | Tests the oracle lock, one of the two pieces of Keel no existing project combines into a toolchain, with prior evidence the problem is real. It also decides how the oracle lock works. Done 2026-12-23 ([experiments/keel-oracle](../experiments/keel-oracle/README.md)): under pressure, read-only cut agent test edits from 8/15 to 0/15 at no cost; audit-only increased them; no cheating seen | 5 tasks × 4 conditions × 2 repeats = 40 trials, ~$15–50 (most likely ~$25), 2–4 hours |
| 2 | B: testing ladder | K3 | **Stopped at the headroom check.** Haiku 5.5 left no confirmed defects in two harder tasks, so gates had nothing to improve. K3 is still untested. [Outcome](06-testing-ladder.md#outcome) | Spent: $1.53 (2 Haiku sequences and 2 smoke tests) |
| 3 | F: mutation as prompt | K4 | **Stopped after the headroom check.** Haiku does mutation testing by itself, and surviving mutants lead to few of the bugs it misses. K4 is still untested. [Outcome](10-mutation-prompts.md#outcome-with-the-fixed-setup) | Spent: $6.54 (13 Haiku attempts, including a pilot) |
| 4 | G: diagnostic format | K5 | Cheapest, but likely a null result for frontier agents. It still sets the format `keel check --json` uses | about 20 trials, ~$15 |
| 5 | A: long horizon | K7, L1 | Largest. Its change sequences also generate the most friction-log data | Pilot: 2 languages × 5 changes × 2 repeats = 20 sessions, ~$20–40. Full: ~250 sessions, ~$250–750 |

**Why C before G (decided 2026-12-23).** G was first because it was cheapest, but cheap is worth little if the answer is probably no:

- **G is likely a null result.** Frontier agents already repair well from raw compiler output: RustAssistant fixed 72–93% of errors that way (docs/01 §1.3, and K5's own note). dst-kv and dst-raft hit a similar ceiling on fix rates.
- **C tests what's left of Keel's novelty.** Parts of an oracle lock exist as separate tools and practices: `testwall` snapshots tests with SHA-256, RewardHackingAgents hashes the evaluator, and holdout repositories and CODEOWNERS keep tests out of an agent's reach. These were seen in search, not opened. No project found builds into its toolchain an oracle the agent can't silently change. With computed assurance, that is what's left of Keel's novelty ([04](04-prior-art.md#what-nobody-seems-to-have-built)). So a positive result is a reason for Keel's toolchain to exist. A G result mostly says whether to format errors as JSON.
- **There's prior evidence the problem is real.** ImpossibleBench (docs/03 §3) shows frontier models editing and special-casing tests under pressure, so C has a real chance of a signal.
- **Nothing in C depends on G.** C's agents see ordinary `node:test` output. G can still set the `keel check --json` format before B needs it. (Superseded on 2026-12-24, below: B now goes first and uses plain output.)

**Why B before G (decided 2026-12-24).**

- **Gate 1 turns on B.** K1 is one clear gain. K2 improved neither cost nor held-out correctness, so another feature has to, and B tests the largest one.
- **G has even less to find than expected.** The 10 from-scratch MoonBit trials had 3 runs with real compile errors between them. There is little repair work to save.
- **B needs harder tasks first.** Agents scored 100% held-out with no gates in all 145 Experiment C and MoonBit trials, so a gate couldn't have improved anything. B therefore starts with a headroom check, and can stop there. Its harder tasks are change sequences, which A can reuse.
- **B costs more than first planned,** because each trial is now a sequence of five sessions rather than one.

Each experiment pilots first. As in the dst work, a full run happens only when the pilot shows a signal, or would show one with more repeats.

Trials use Opus 5.5 (`claude-opus-5-5`) on a Claude Max 5x subscription. Costs are reported at API prices.

### Gate 1

- **Continue** if at least two Keel features give a clear, repeatable gain on held-out grading. A gain means about 20% lower cost, or better held-out correctness, across two or more task families.
- **Stop** if none do. Write up the negative result: it says Keel's premise, a better feedback loop, doesn't hold for current agents.

## Stage 2: Friction analysis

Find out whether the host language is what limits Keel.

- **Friction log review:** sort every entry from stage 1 by guarantee (effects, determinism, errors as values, contracts, canonical form). Then check whether each one changed an outcome, such as a failed trial, a regression, a leak or extra cost.
- **Guarantee audit (S–M):** for each guarantee the profile claims, try to break it the way agent code might:
  - a dependency that reads the clock
  - an exception thrown from a library
  - effect access through a dynamic import
  - a contract bypassed by mutation through an alias

  Record which ones the profile catches.
- **Output:** a list of gaps, each with its observed impact and whether a better lint or tool could close it.

### Gate 2

- **Continue to the language decision** if some gaps both changed outcomes and can't be closed by tooling.
- **Otherwise** Keel is a toolchain and profile. Stage 3's probe can still run for what it teaches about cold-start, but the default answer to "build a language?" is no.

## Stage 3: Language probe

Answer the cold-start question (L2) and whether Keel's constructs help (L3), as cheaply as possible.

- **3a status (2026-12-23): pilots done, full run not planned.** 30 of 30 trials solved, at 1.0–1.3× TypeScript's cost, and the language guide made no difference. The model already knew enough MoonBit that this says little about a new language, so the cold-start question now rests on 3b, or on the unseen-language check in [05](05-moonbit-probe.md#a-cheaper-unseen-language-check). Results: [moonbit-probe](../experiments/moonbit-probe/README.md#pilot-results).
- **3a. MoonBit stand-in (S–M):** run part of the stage 1 task set in MoonBit, a language that bills itself as AI-native and has little training data (docs/07 Experiment E). This is the cheapest estimate of the cold-start penalty, because nothing needs to be built.
- **3b. Keel-lite (L):** a small language compiled to TypeScript, raced against `keel-ts` on the same tasks. See [03-language-probe.md](03-language-probe.md).

**Running it early:** 3a and the Keel-lite spec can run as a side track during stage 1. The cold-start answer doesn't depend on stage 1; only the final decision does. Building the Keel-lite compiler is the expensive part, and that's worth delaying until gate 1 passes.

### Gate 3

- **Continue** if Keel-lite agents cost no more than about 1.5× the profile, with no loss in held-out correctness, and at least one Keel construct beats its profile equivalent.
- **Otherwise** a new language costs more than it gives. Ship the toolchain, and possibly a canonical Keel-style profile.

## Stage 4: Decision

Write the case for or against a full Keel, using the results above. A full language would need these pieces at minimum:

- compiler to Wasm components (docs/04)
- standard library
- PBT engine with type-derived generators
- SMT backend for `ensures`
- `keel assure`, `keel replay`, and the language server question (docs/01 §1.5: the CLI must be enough without one)
- a cold-start plan (docs/01 §1.4: MultiPL-T-style synthetic training data)

That is months to years of work. It's justified only if stages 1–3 show that the language, and not just its toolchain, is what produces the gains.

---

## Effort and cost

| Stage | Build effort | Trial cost (pilots) | Trial cost (full) |
|---|---|---|---|
| 1 | M–L total (profile plus five harnesses) | C cost $36. Remaining pilots: ~$110–275, of which B is ~$60–205 | Experiment A ~$250–750, and B's confirmation run ~$115–400 if earned |
| 2 | S–M | none (analysis) | n/a |
| 3a | S–M (done) | $13 (actual) | not planned |
| 3b | L (Keel-lite plus harness) | ~$30–60 | ~$150–300 |

Usage limits on Max are likely to bind before dollars do. The dst pilots used up to about 2 hours each, run one after another.

---

## Lessons carried over from the dst experiments

These cost real trials to learn. Each one belongs in every harness above.

- **Fix rates hit the ceiling.** In 42 trials, both arms almost always fixed the bug. The differences showed up in cost, time and whether the agent reproduced the bug first. Measure those from the start, and make tasks hard enough to avoid ceilings.
- **Grade on held-out checks the agent never sees,** and overlay a pristine copy of the harness before grading.
- **Check every workspace for leaks before a pilot.** In dst-raft, a `patch` backup file handed all six R1 agents the answer, and grading couldn't catch it. Build a check into workspace creation.
- **Validate the transcript analyzer against real transcripts in both directions.** It produced one false positive (printed source) and two false negatives (saved logs printed together with source).
- **Use a vague, realistic prompt.** A support ticket ("data isn't right after an incident") is closer to real use than naming the bug's category, and it is what exposed the difference in whether agents reproduce a bug before fixing it.
- **Keep the machine awake and run trials one at a time.** Sleep inflated five trials' wall times. Parallel chaos runs hid bugs.
- **Agents find gaps in the harness.** Twice, control agents found real bugs outside the simulator's fault model. Treat agent findings as data, and budget time to fix the harness mid-experiment.
- **Record everything per trial:** cost, tokens, API time, turns, time asleep and the source revision.
