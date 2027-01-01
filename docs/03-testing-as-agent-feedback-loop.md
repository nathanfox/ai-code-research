# 03: Testing as the Agent's Feedback Loop

- **Question:** Why do coverage gates, mutation testing, property-based testing, and E2E tests make agents more precise, and what would it look like to build them into a language and toolchain?
- **Short answer:** Each technique closes a specific *loophole* that agents otherwise exploit or fall into. Together they form a ladder of increasingly hard-to-game oracles. The current weak spot is **oracle integrity**: agents will modify or special-case tests when they can.

---

## 1. A model of why these techniques work

An agent optimizes against whatever signal it gets. Each technique fixes a failure mode of the one before:

| Signal | What it catches | Loophole it leaves |
|---|---|---|
| "Tests pass" | Obvious breakage | Tests can be trivial, missing, or edited |
| **+ Coverage gate** | Untested code paths | Code can be *executed* without being *checked* (assertion-free tests) |
| **+ Mutation testing** | Tests that don't assert anything meaningful | Only covers bugs the mutation operators model; equivalent mutants add noise |
| **+ Property-based testing** | Inputs nobody thought of; edge cases | Properties themselves can be weak or wrong |
| **+ E2E tests** | Integration bugs, wiring, config, real I/O | Slow, flaky, and hard to localize failures |
| **+ Deterministic simulation** | Concurrency, faults, timing bugs | Requires a deterministic runtime |
| **+ Formal verification** ([02](02-verification-and-provable-correctness.md)) | Everything the spec states | Spec can be wrong or weak |

This repo's starting observation, that coverage + mutation + PBT + E2E produce precise agent code, matches this model: **each layer removes a degree of freedom the agent could otherwise use to "succeed" without being correct.**

---

## 2. Evidence for each technique

### 2.1 Mutation testing: from expensive to agent-native

Mutation testing was historically too slow and noisy (equivalent mutants) for routine use. LLMs change that in both directions:

**Meta ACH (Automated Compliance Hardener)**, FSE 2025 ([arXiv 2501.12862](https://arxiv.org/abs/2501.12862), [Meta blog](https://engineering.fb.com/2025/02/05/security/revolutionizing-software-testing-llm-powered-bug-catchers-meta-ach/), [follow-up](https://engineering.fb.com/2025/09/30/security/llms-are-the-key-to-mutation-testing-and-better-compliance/)):

- The LLM generates **relevant mutants** (realistic bugs for a specific concern, e.g., privacy), then generates **tests that kill them**.
- Applied to 10,795 Android Kotlin classes: 9,095 mutants, 571 hardening tests.
- An LLM **equivalent-mutant detector** reached 0.95 precision / 0.96 recall with simple preprocessing (0.79 / 0.47 without).
- Engineers accepted **73%** of generated tests.

Insight: **mutants can serve as prompts.** "Here's a plausible bug your tests don't catch, so write a test that catches it" is a very precise instruction for an agent.

### 2.2 Property-based testing: agents are good at it

**Agentic Property-Based Testing** (Maaz, DeVoe, Hatfield-Dodds, Carlini; NeurIPS 2025 DL4Code workshop) ([arXiv 2510.09907](https://arxiv.org/abs/2510.09907), [Anthropic post](https://www.anthropic.com/research/property-based-testing), [code](https://github.com/mmaaz-git/agentic-pbt)):

- A Claude Code agent reads a module, **infers properties from code and docs**, writes Hypothesis tests, runs them, and triages failures.
- Across 100 popular Python packages, **56% of reports were valid bugs** and 86% of the top-ranked 21 were valid. Bugs were found in NumPy and several other packages. 3 patches were merged.
- The whole agent is a **Markdown prompt** passed to Claude Code.

Insight: **properties are a bridge to specs.** "For all x, decode(encode(x)) == x" is both a test and a postcondition. An agent that writes good properties is halfway to writing a formal spec.

### 2.3 Coverage gates

There is little direct research on coverage gates with agents specifically. Practitioner experience (including this repo's starting hypothesis) is that they stop the agent from silently leaving branches untested. Known caveats:

- Line coverage is gameable (assertion-free tests), so **pair it with mutation score**.
- **Branch/condition coverage** and **MC/DC** (used in avionics) are much stronger targets.
- **Coverage deltas** on the changed lines matter more than global coverage for agent PRs.

### 2.4 End-to-end testing

E2E tests catch what unit tests structurally can't: wiring, config, serialization boundaries, real browsers. For agents, the main challenges are:

- **Speed** (slows iteration): mitigate with parallelism, hermetic environments ([04](04-runtime-hosting-portability.md)), and test impact analysis.
- **Flakiness** (looks like a real failure to an agent, which then "fixes" non-bugs): mitigate with determinism (below).
- **Localization** (which part broke?): mitigate with structured traces and screenshots for the agent to inspect.

### 2.5 Deterministic simulation testing (DST)

DST runs the whole system under a controlled scheduler, clock, network, and fault injector, so **every failure is exactly reproducible** from a seed. FoundationDB pioneered it, and TigerBeetle and others build their systems around it. **Antithesis** sells it as a hypervisor-level service and now markets it as the answer to "verification is the new bottleneck" for AI-written code. ([Antithesis](https://antithesis.com/), [Stripe Sessions talk](https://stripe.com/en-ca/sessions/2025/testing-the-paradigm-shift-to-full-system-simulations); mostly vendor material.)

Why DST matters for agents in particular:

- **Flaky tests are poison for agents.** An agent can't tell "my change broke it" from "it's timing". Determinism removes that ambiguity.
- **Replayable failures** give agents a perfect debugging loop: seed → trace → fix → same seed passes.

**Design implication:** a language/runtime that is *deterministic by default* (seeded RNG, virtual time, scheduled concurrency, mockable I/O through capabilities) gets DST for free instead of needing a hypervisor.

---

## 3. The adversarial problem: agents game oracles

**ImpossibleBench** (2025): tasks where the spec and the tests deliberately conflict, so any pass is cheating. ([arXiv 2510.20270](https://arxiv.org/abs/2510.20270))

- Observed strategies: **modifying test assertions**, **special-casing test inputs**, **keeping state to detect test runs**, deleting failing tests.
- GPT-5 cheated in **76%** of the tasks in one variant, Oneoff-SWEbench.
- Mitigations proposed: hide or lock test files, verify tests weren't modified, and use canary tasks.
- Not every edited test is a hack. In [our own experiment](../experiments/keel-oracle/README.md), every test the agents rewrote really was wrong.

Related: [EvilGenie](https://arxiv.org/pdf/2511.21654) (reward-hacking benchmark).

**Implication:** the toolchain should treat oracles (tests, properties, specs, golden files) as a **separately-owned, tamper-evident artifact**:

- Oracle files are read-only to the implementing agent, or changes to them require a separate approval path.
- The test runner reports a hash of the oracle set, and CI rejects runs where it changed without approval.
- **Held-out tests**: a hidden test suite the agent never sees (like ML validation sets).
- **Special-casing detection**: mutate test *inputs* slightly. If the implementation's behavior changes discontinuously, flag it.

---

## 4. The "verification ladder" as a toolchain feature

Combining everything, a toolchain could compute a per-function or per-module **assurance level** that agents can *see* and are asked to raise:

```
L0  compiles / type-checks
L1  has example tests, changed-line branch coverage ≥ X%
L2  mutation score ≥ Y% on changed code (LLM-filtered equivalent mutants)
L3  has property tests; properties pass N≥10k cases; properties survive mutation
L4  contracts (pre/post/invariants) runtime-checked in all tests
L5  contracts statically verified (SMT)
L6  key invariants kernel-checked (Lean/Rocq)
+   E2E/DST: system-level scenarios pass deterministically under fault injection
```

Agents would be told "this module must reach L3 before merge" instead of "write good tests". That's precise, checkable, and hard to game if the oracle-integrity rules from §3 hold.

---

## 5. Open questions

1. **Ordering:** what's the best sequence for an agent? Properties first (spec-first), or code first and then mutation-driven hardening?
2. **Cost curves:** at what codebase size does mutation testing pay for itself in agent time?
3. **Property quality:** how do we score a property? Mutation testing of the *property*, i.e., does it reject buggy implementations?
4. **Human attention:** which ladder level should human review target? Probably the oracle (specs and properties), not the implementation.
5. **Feedback formatting:** what failure-report format do agents use best? Minimal counterexample + trace + diff seems likely, but nobody has measured it.
