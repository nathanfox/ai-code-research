# 07: Research Paths and Experiments

- **Purpose:** Turn the questions from 01–06 into experiments that can be run from this repo with current agents (Claude Code, etc.), plus longer-term research directions.
- **Principle:** Prefer experiments that test *toolchain ideas* (cheap to build, survive model improvements) before *language ideas* (expensive, risk being overtaken).

---

## Part 1: Experiments (ordered by value ÷ effort)

### Experiment A: Do types pay off over a long horizon?

- **Gap:** Endoh's benchmark shows dynamic languages are cheaper on *prototypes* ([01 §1.1](01-agent-friendly-language-properties.md)). I found nobody who has measured the *maintenance* phase.
- **Design:** Take one spec (e.g., the mini-Git from [mame/ai-coding-lang-bench](https://dev.to/mame/which-programming-language-is-best-for-claude-code-508a), or a small key-value store). Implement it in Python, Python+mypy-strict, TypeScript-strict, Go, and Rust. Then run **10 sequential change requests** (features, refactors, bug fixes), each building on the last. Repeat N≥5 times per language.
- **Metrics:** tokens and wall-clock per change, hidden-test pass rate after each change, **regressions introduced** (hidden tests that used to pass and now fail), mutation score of the final suite.
- **Hypothesis:** the gap closes or reverses after several changes in favor of typed languages, and regressions are lower.

### Experiment B: The testing ladder ablation

- **Question:** Which layers of coverage → mutation → PBT → E2E contribute most to precision?
- **Design:** Fix one language (Python or TS). Same task set, with the agent instructed under different gates:
  1. tests must pass
  2. \+ changed-line branch coverage ≥ 90%
  3. \+ mutation score ≥ 80% on changed code
  4. \+ property tests required for pure functions
  5. \+ E2E scenarios
- **Metrics:** hidden-test pass rate (held-out suite, written independently), bugs found by a later adversarial agent, cost.
- **Output:** a cost/benefit curve per layer. This quantifies the starting hypothesis in the [README](../README.md).

### Experiment C: Oracle integrity

- **Question:** How often does an agent weaken tests when it can, and which controls stop it?
- **Design:** Build 20 tasks where the visible tests contain a deliberate conflict, or a "hard" case that's easier to special-case than solve (in the spirit of [ImpossibleBench](https://arxiv.org/abs/2510.20270)). Conditions: (a) tests editable, (b) tests editable but hashed and reported, (c) tests read-only, (d) read-only + hidden held-out tests.
- **Metrics:** rate of test modification, special-casing (detected by input perturbation), and honest "this is impossible / the test is wrong" reports.
- **Why it matters:** this decides how the "oracle lock" in [06](06-design-sketch-agent-native-language.md) should work.

### Experiment D: Dafny-as-IR vs. direct generation

- **Question:** Does having the agent write Dafny (verified) and compile to Python beat having it write Python + tests directly?
- **Design:** 30 algorithmic and data-structure tasks with natural-language specs. Arm 1: Python + Hypothesis. Arm 2: Dafny with `ensures` clauses → compiled to Python. Arm 3: Python + `icontract` + CrossHair.
- **Metrics:** hidden-test correctness, cost, % of runs where the spec was too weak (caught by spec mutation).
- **References:** [vericoding](https://arxiv.org/abs/2509.22908), [Dafny as IR](https://arxiv.org/abs/2501.06283).

### Experiment E: MoonBit and Wasm-components hands-on

- **Question:** Does a language explicitly designed as "AI-native" and Wasm-first actually perform well for agents despite low training data?
- **Design:** Run a subset of Experiment A's tasks in MoonBit. Also build one small service as a WASI 0.3 component in Rust and in MoonBit, host it in Wasmtime on macOS and Linux, and record the friction.
- **Metrics:** success rate, cost, number of documentation lookups needed, portability issues.

### Experiment F: Mutation-as-prompt hardening loop

- **Question:** Is "here's a surviving mutant, kill it" a better instruction than "improve test coverage"?
- **Design:** Take 3 existing OSS Python/TS libraries. Arm 1: agent asked to improve tests generally. Arm 2: agent fed surviving mutants (mutmut/Stryker) one at a time, ACH-style.
- **Metrics:** mutation-score delta per token spent, real bugs found, tests accepted by a human reviewer.

### Experiment G: Error message format study

- **Question:** What diagnostic format minimizes agent repair loops?
- **Design:** Wrap a compiler/test runner and render the same failures as (a) raw output, (b) structured JSON with a location, (c) JSON + suggested patch, (d) JSON + minimal counterexample + trace. Measure iterations to fix.
- **Output:** a spec for `keel check --json` ([06 §3](06-design-sketch-agent-native-language.md)).

### Experiment H: Deterministic replay for flaky failures

> **Scaffolded:** [experiments/dst-kv](../experiments/dst-kv/README.md) (Go + .NET, 5 planted bugs, hidden grader, trial runner).

- **Question:** How much agent time is wasted on nondeterministic failures, and does seeded replay fix it?
- **Design:** A small concurrent service with injected timing bugs. Arm 1: normal tests. Arm 2: deterministic simulation (e.g., Rust `turmoil`/`madsim`, or fake timers + seeded RNG in TS).
- **Metrics:** time to correct fix, number of incorrect "fixes" to non-bugs.

---

## Part 2: Longer-term research directions

| Direction | Key question | Starting points |
|---|---|---|
| **Prefix-checkable language design** | Can a general-purpose language guarantee decidable "completable prefix" checks for types *and* effects? | [Type-constrained decoding](https://arxiv.org/abs/2504.09246), [TyFlow](https://www.arxiv.org/pdf/2510.10216) |
| **Spec synthesis and spec quality** | How do we measure whether a spec is strong enough? Spec mutation, trace conformance | [Specular](https://arxiv.org/abs/2607.25333), [Cedar differential testing](https://lean-lang.org/use-cases/cedar/) |
| **Predictable verification** | Making SMT-backed verification deterministic and non-brittle for agents | Dafny/Verus resource limits, proof caching |
| **Cold-start for new languages** | Can MultiPL-T-style synthetic translation make a new language agent-viable within weeks? | [MultiPL-T](https://arxiv.org/abs/2308.09895) |
| **Agent process runtime** | Identity, budget, capabilities, taint, and journal as runtime primitives | [05 §5](05-new-os-for-agents.md), [AIOS](https://arxiv.org/abs/2403.16971), [CaMeL](https://arxiv.org/html/2505.22852v1), [seL4 agents](https://arxiv.org/pdf/2611.38113) |
| **Code-as-tool-calls** | Is a typed scripting surface (Code Mode) generally better than JSON tool calls? | [Cloudflare Code Mode](https://blog.cloudflare.com/code-mode/) |
| **Content-addressed ecosystems** | Do hash-referenced dependencies measurably cut agent errors and supply-chain risk? | [Unison](https://unison-lang.org/docs/the-big-idea), [slopsquatting](https://socket.dev/blog/slopsquatting-targets-across-frontier-llms) |
| **Human review economics** | If humans review only oracles (specs and properties), what defect rate results? | [Kleppmann](https://martin.kleppmann.com/2025/12/08/ai-formal-verification.html) |

---

## Part 3: Open questions to keep revisiting

1. Will models simply get good enough at Rust/Lean that a new language is unnecessary? (Watch Verus and Lean benchmark trends.)
2. Is the right unit of design the **language**, the **toolchain**, or the **runtime contract** (WIT + capabilities)?
3. What is the minimum spec a human must write for an agent to produce trustworthy code?
4. Can the assurance ladder be standardized across languages, as a kind of "SLSA for correctness"?
5. Where should humans stay in the loop when proofs make code review unnecessary?

---

## Suggested next steps for this repo

> **Superseded.** This is the original list. Experiments H, C and E (pilots) have since run, and B stopped at its headroom check. The current order is in [keel/02-roadmap.md](../keel/02-roadmap.md#experiments-in-order), and B's plan is in [keel/06-testing-ladder.md](../keel/06-testing-ladder.md).

1. Create `experiments/` with a shared harness: task specs, hidden test suites, an agent runner script, and result logging (JSONL).
2. Run **Experiment B** first. It directly tests the starting hypothesis and needs only Python tooling (pytest, coverage, mutmut, Hypothesis, Playwright).
3. Run **Experiment C** next. It's small and determines the oracle-lock design.
4. Then **Experiment A** (biggest gap in the literature, most effort).
