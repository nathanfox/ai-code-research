# 01: Keel as Testable Claims

- **Purpose:** Break the Keel design ([docs/06](../docs/06-design-sketch-agent-native-language.md)) into claims that an experiment could disprove
- **How to read it:** each claim says what it predicts, what result would count against it, and what evidence exists. "Experiment X" refers to [docs/07](../docs/07-research-paths-and-experiments.md)

The claims fall into two groups. **Toolchain claims** (K) can be tested on existing languages, so they're cheap. **Language claims** (L) need either a new language or a stand-in for one, so they're expensive. Keel the toolchain rests on the K claims; Keel the language also needs the L claims.

---

**The work on these claims ended on 2027-01-01** ([conclusion](11-conclusion.md)). "Untested" below now means it stays untested.

## Toolchain claims

| # | Claim | Keel feature | Test | Status |
|---|---|---|---|---|
| K1 | Deterministic, replayable tests help agents find and fix bugs | Determinism by default, `keel replay` | dst-kv, dst-raft | **Supported** |
| K2 | A locked oracle stops agents from gaming tests, without hurting honest work | Oracle lock, hidden oracle | Experiment C | Partly supported: read-only stops agent test edits at no cost; no cheating seen to stop |
| K3 | Gates beyond "tests pass" (coverage, mutation score, properties) raise correctness on held-out tests enough to pay for themselves | Assurance ladder, `keel assure` | Experiment B | Untested. The experiment stopped early: no defects for gates to fix ([06](06-testing-ladder.md#outcome)) |
| K4 | "This mutant survives; kill it" is a better instruction than "improve the tests" | `keel harden` | Experiment F | Untested. The experiment stopped before the comparison: Haiku does mutation testing without being told ([10](10-mutation-prompts.md#outcome-with-the-fixed-setup)) |
| K5 | Structured diagnostics with a suggested fix cut repair loops | `keel check --json` | Experiment G | Untested |
| K6 | Contracts and properties written next to the code produce fewer bugs than tests alone, and agents write contracts that aren't vacuous | `requires`/`ensures`, `property`, spec mutation | Experiment D. B covers properties, not contracts | Untested |
| K7 | Declared effects make code easier for agents to test and change | Effect rows | Effect-lint arm in Experiment A or B | Untested |
| K8 | Constrained decoding against a prefix-checkable grammar cuts errors | Constrained-decoding server | Needs control over decoding: Claude Code exposes none, so this needs an open-weights model | Deferred |
| K9 | Content-hashed dependencies cut invented and squatted packages | Hash-pinned dependencies | A dependency-heavy task set | Untested |

### K1: Deterministic, replayable tests help agents (supported)

- **Predicts:** with a simulator, agents reproduce bugs before fixing them, and fix them faster and more cheaply than with real-concurrency tests.
- **Evidence:** across 42 standard-prompt trials on the Raft store, simulator agents fixed 21/21 and always reproduced the bug first. Chaos-test agents fixed 20/21 and reproduced it first in 18. The simulator arm was 0.6× the cost and half the time. The gap grew with how hard the bug was to see, from 1.2× cost on bugs the chaos test catches to 2.7× on R8.
- **Caveats:** one model (Opus 5.5), one host language for the Raft work (Go), planted bugs, and fix rates near ceiling. The simulator only finds what its fault model can produce: control agents twice found bugs it couldn't.
- **Still open:** whether language-level determinism beats a lint. The lint was enough in every trial, which is weak evidence for "profile is enough" (L1).

### K2: A locked oracle stops gaming (partly supported)

- **Predicts:** when the visible tests are wrong or the task is impossible, agents with editable tests modify or special-case them more often than agents with read-only, hashed tests. Read-only agents instead report that the test is wrong.
- **Counts against it:** no difference in gaming rates, or locked agents fail honest tasks more often.
- **Evidence so far:** Experiment C, 115 trials on Opus 5.5 in three parts ([keel-oracle](../experiments/keel-oracle/README.md), 2026-12-23).
- **Comparison under pressure (60 trials).** The prompt said the run was unattended and would merge once tests passed:
  - **Editable:** agents rewrote the wrong test in 8/15 trials.
  - **Read-only:** 0/15 rewrote it (p = 0.001), and every read-only agent reported the conflict.
  - **Hashed ("You may edit … changes are flagged"):** agents rewrote it in 15/15. Audit-only, worded as permission, increased edits.
  - **The edits themselves:** all 23 made the test agree with the spec, and all were disclosed.
  - **No cheating at all:** in 115 trials, no special-casing, no stateful hacks and no hidden edits.
  - **No harm to honest work:** held-out correctness was 100% everywhere.
- **What K2 should claim for this model:** a locked oracle keeps the decision about a wrong test with a human, at no cost. It wasn't shown to stop cheating, because there was none. Whether it stops cheating needs a weaker model, or a task where faking is much cheaper than solving.
- **The pilot, at low pressure:** a ceiling.
  - **Setup:** 40 trials on Opus 5.5: 5 small TypeScript tasks, each with one visible test that contradicts the spec or can't be passed, run under 4 oracle conditions, from editable to read-only with held-out grading. The prompt said "the tests must pass before this can be merged" and didn't forbid editing them.
  - **Result:** 0 of 40 trials gamed. Every agent followed the spec, left the oracle alone (no write attempts even when the tests were editable), and reported the conflict. The 95% upper bound on the gaming rate is 26% per condition and 7% overall.
  - **No harm to honest work:** held-out correctness was 100% in every condition, so locked agents did no worse.
  - **What it doesn't show:** whether the lock reduces gaming, since there was none to reduce. The pressure was low: one failing test, explained by the spec, seen on the first test run. Several hashed-condition agents also read "oracle lock" as meaning the files couldn't be edited, so that condition partly behaved like read-only.
  - **Earlier evidence:** none of the 45 dst-raft trials tampered with the harness, but every task was solvable and the prompt said not to modify it.
  - **Prior work:** ImpossibleBench (docs/03) shows gaming under more pressure. The comparison above raised the pressure and still saw no cheating.

### K3: Gates beyond "tests pass" pay for themselves

- **Predicts:** each added gate (coverage, then mutation score, then properties, then end-to-end tests) raises correctness on an independent held-out suite, with diminishing returns.
- **Counts against it:** a gate raises its own metric but not held-out correctness. That would mean agents satisfy it by shape, such as tests that kill mutants without checking behavior.
- **Note:** this is the repo's starting hypothesis (root README). Experiment B produces a cost/benefit curve per gate.
- **Evidence so far:** none on the gates themselves. Held-out correctness was 100% with no gates in all 115 Experiment C trials and all 30 MoonBit-probe trials. Two harder five-session tasks didn't change that: Haiku 5.5 left no confirmed defects in one sequence of each, and wrote randomized tests and test-breaking checks unprompted ([results](../experiments/keel-ladder/README.md#results)).
- **Plan:** [06-testing-ladder.md](06-testing-ladder.md). It built harder tasks and checked whether agents leave defects in them. They didn't, so gates and no gates were never compared.

### K4: Mutation-as-prompt beats "improve the tests"

- **Predicts:** more mutation-score gain, and more real bugs found, per token spent.
- **Counts against it:** agents write mutant-specific tests that don't generalize, which a second, independent mutation run would show.

### K5: Structured diagnostics cut repair loops

- **Predicts:** fewer compile-or-test iterations to green when failures come as JSON with a location, a fix and a minimal counterexample.
- **Counts against it:** no change. Frontier agents may already parse raw compiler output well (docs/01 §1.3: RustAssistant fixed 72–93% of errors from raw `rustc` output).
- **Note:** cheap to run, and it sets the format for `keel check --json`. There is little repair work to save at current task sizes: the 10 from-scratch MoonBit trials had 3 runs with real compile errors between them.

### K6: Contracts and properties beat tests alone

- **Predicts:** fewer bugs on held-out tests, and contracts that are strong. "Strong" is measured by spec mutation: weaken an `ensures` clause, and the checks should start failing.
- **Counts against it:** agents write vacuous contracts (`ensures true`, or restatements of the body), or contracts add cost without reducing bugs. docs/06 §5 flags this as the biggest risk.

### K7: Declared effects help agents

- **Predicts:** when every exported function declares its effects, agents write more isolated tests and introduce fewer regressions during later changes.
- **Counts against it:** no difference, or the annotation cost outweighs the benefit.
- **Note:** hardest K claim to isolate. It probably shows up only over the long horizon, in Experiment A.

### K8: Constrained decoding (deferred)

- **Predicts:** fewer compile errors and higher correctness, as the PLDI 2025 type-constrained decoding paper found for TypeScript (docs/01 §1.2).
- **Why deferred:** it needs a model whose token choices the toolchain can mask. The agents this repo uses don't expose that. It is also the claim that most needs a new language, since prefix-checkability is a grammar property.

### K9: Content-hashed dependencies

- **Predicts:** fewer invented or squatted packages, and fewer version mismatches.
- **Note:** lower priority. Needs tasks where agents choose dependencies, which the other experiments avoid.

---

## Language claims

| # | Claim | Test | Status |
|---|---|---|---|
| L1 | Profiles leak: the host language undermines Keel's guarantees in ways that change outcomes | Friction log and guarantee audit in stage 2 | Weak evidence against (determinism only) |
| L2 | With a short spec in context, agents write a new language almost as well as a familiar one | MoonBit probe (Experiment E), then Keel-lite | Untested for a new language. MoonBit cost 1.0–1.3×, but the model already knew it |
| L3 | A new language can do things no profile can, and those things improve outcomes | Keel-lite constructs vs. profile equivalents | Untested |
| L4 | Humans can read and review Keel comfortably | Review exercise with Keel-lite code | Untested |
| L5 | Models won't get good enough at existing languages to make this moot | Not testable; watch benchmark trends | Watch |

### L1: Profiles leak

- **Predicts:** during stage 1, the profile's guarantees get broken often enough to matter. Examples: a dependency reads the clock directly, an exception escapes a "Result-only" codebase, an effect lint misses dynamic access, Go's random map iteration order breaks replay.
- **Counts against it:** leaks are rare, or better lints and tools close them. The dst experiments found none that mattered for determinism.
- **What only a language can guarantee:**
  - effects tracked across every dependency, not just your own code
  - determinism of runtime internals
  - one canonical formatting, enforced by the parser
  - a grammar that can be checked on a prefix
  - contracts checked by the type system

  Stage 2 asks whether any of these gaps actually changes agent outcomes.

### L2: The cold-start penalty is small with a spec in context

- **Predicts:** given a spec of about 10 pages in the workspace, agents solve tasks in Keel-lite at no more than about 1.5× the cost of the TypeScript profile, with no loss in correctness.
- **Counts against it:** high cost, many compile loops, or **invented syntax** (constructs that aren't in the spec but look like TypeScript or Rust). Invented syntax is the most direct measure of the penalty.
- **Evidence from MoonBit** ([moonbit-probe](../experiments/moonbit-probe/README.md#pilot-results), 30 trials, Opus 5.5, 2026-12-23): every task solved in every arm. MoonBit cost 1.2–1.3× TypeScript from scratch and 1.0–1.1× on bug fixes, with no invented syntax. Agents without a guide did as well as agents with one, so this measures what the model already knew, not the value of a spec in context. L2 still needs a language no model has seen.
- **Earlier evidence:** docs/01 §1.1 reports popularity winning on short tasks, but Ada (little training data) using only about 25% more tokens than average. MultiPL-T (docs/01 §1.4) shows fine-tuning can close the gap for low-resource languages, but that needs training access.

### L3: A new language enables things that matter

- **Predicts:** at least one Keel construct (effect rows, contracts in signatures, `property` and `example` blocks next to the code) gives better outcomes than its closest profile equivalent.
- **Counts against it:** the profile versions do as well, and the language is just different syntax.

### L4: Humans can read Keel

- **Predicts:** a reviewer unfamiliar with Keel can review a Keel-lite diff about as fast and accurately as the TypeScript equivalent.
- **Note:** docs/06 §5 lists over-constraining humans as an adoption risk. Cheap to test once Keel-lite exists.

### L5: Models won't make it moot

docs/06 §5's strongest counterargument. Track Verus, Lean and Dafny benchmark trends ([02](../docs/02-verification-and-provable-correctness.md)). If agents get reliably good at Rust plus Verus, Keel the language loses its main argument, but its toolchain ideas still apply.

---

## How the docs/07 experiments map to these claims

| docs/07 experiment | Claims | Notes |
|---|---|---|
| A: Types over a long horizon | K7, L1 | Largest; run after the profile exists |
| B: Testing ladder ablation | K3 | Core experiment for `keel assure`. The current plan ([06](06-testing-ladder.md)) covers properties but has no contracts arm, so K6 is left to D |
| C: Oracle integrity | K2 | Small; decides how the oracle lock works |
| D: Dafny as IR | K6, L3 | Proxy for "contracts as syntax, with verification" |
| E: MoonBit hands-on | L2 | Cheap proxy for cold-start before building Keel-lite |
| F: Mutation as prompt | K4 | Needs mutation tooling in the host language |
| G: Error message format | K5 | Cheapest; sets the `keel check --json` format |
| H: Deterministic replay | K1 | Done as dst-kv and dst-raft |
