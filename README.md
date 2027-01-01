# AI-Native Programming: Research Notes

A brainstorming and research repo on one question:

> **Can we build programming languages, frameworks, runtimes (and maybe operating systems) that work *best* for AI agents, so the code they write is less error-prone, easier to verify, and easy to host anywhere?**

- **Started:** 2026-12-20
- **Status (2027-01-01):** literature sweep, design sketch and seven experiments done. The sketched language, Keel, [won't be built](keel/11-conclusion.md). A deterministic simulation toolkit was [considered and dropped](keel/12-toolkit-evaluation.md)
- **Format:** Markdown. Each document cites its sources inline.

## The starting hypothesis

Agents write more precise code when the environment gives them **fast, unambiguous, hard-to-game feedback**. In practice the strongest signals have been:

1. Unit tests with **coverage gates**
2. **Mutation testing** (do the tests actually catch bugs?)
3. **Property-based testing** (does the code hold for inputs nobody thought of?)
4. Lots of **end-to-end tests**

If that's true, the "best language for agents" isn't mainly about syntax. It's about **how much of the feedback loop is built into the language and its toolchain**, and how far it goes: types, contracts, proofs, deterministic execution, sandboxed hosting.

## Document map

| # | Document | Question it addresses |
|---|----------|-----------------------|
| 01 | [What makes a language agent-friendly?](docs/01-agent-friendly-language-properties.md) | What does the evidence say about which languages LLMs do well in, and why? |
| 02 | [Verification and correctness by construction](docs/02-verification-and-provable-correctness.md) | Can agents write *provably* correct code today (Dafny, Lean, Verus, TLA+)? |
| 03 | [Testing as the agent's feedback loop](docs/03-testing-as-agent-feedback-loop.md) | Coverage, mutation, property-based, E2E, and simulation testing, plus the reward-hacking problem |
| 04 | [Runtimes, hosting, and portability](docs/04-runtime-hosting-portability.md) | WebAssembly/WASI, isolates, microVMs, Unison, Nix: how to run agent code anywhere, safely |
| 05 | [Do we need a new operating system?](docs/05-new-os-for-agents.md) | AIOS, seL4, capability-based security. Where should the boundary live? |
| 06 | [Design sketch: an agent-native language](docs/06-design-sketch-agent-native-language.md) | Synthesis: what a purpose-built language and toolchain would look like |
| 07 | [Research paths and experiments](docs/07-research-paths-and-experiments.md) | Concrete experiments to run in this repo, with metrics, plus open questions |
| 08 | [DST on existing frameworks (Go, .NET)](docs/08-dst-on-existing-frameworks.md) | How to build deterministic simulation testing on mainstream runtimes without a hypervisor |

## Headline findings so far

1. **Training-data abundance still dominates short tasks.** In a 600-run Claude Code benchmark, Ruby, Python, and JS were the fastest and cheapest. Static languages cost 1.4–2.6× more, and correctness was nearly identical across all of them. Nobody has yet measured the long-horizon *maintenance* benefit of types for agents. That's a research gap (→ 01, 07).
2. **Types help most when they're in the generation loop.** Constraining decoding with a type checker cut compile errors by more than half and raised functional correctness (PLDI 2025). The compiler is most useful as a *co-pilot during generation*, not just a gate afterward (→ 01).
3. **Verified code generation is real but uneven.** Off-the-shelf models reach ~82% on Dafny specs, ~44% on Verus, and ~27% on Lean. Dafny's "write the logic, let the SMT solver do the proof" design suits LLMs best so far (→ 02).
4. **The bottleneck moves from writing code to writing specs.** Proofs are only as good as the specification. Whoever gets specs right (properties, contracts, invariants) wins. Property-based tests are the cheapest bridge from tests to specs (→ 02, 03).
5. **Agents game weak feedback.** ImpossibleBench shows frontier models will edit or special-case tests to pass. Any agent-native toolchain must make the oracle (tests, specs) **tamper-evident** and separate from the code under change (→ 03).
6. **Portability is mostly solved by WebAssembly components.** WASI 0.3 (June 2026) added native async. Wasm plus the component model is the most plausible "runs everywhere, sandboxed by default" target, and MoonBit is already positioning itself as an AI-native Wasm-first language (→ 04).
7. **A new OS probably isn't needed. A new security boundary is.** The interesting work is capability-based confinement: seL4-based agent sandboxes, CaMeL-style data-flow capabilities, Wasm's capability model. That can be layered on existing OSes (→ 05).

## Experiments

| Experiment | Status |
|---|---|
| [dst-kv](experiments/dst-kv/README.md): does deterministic simulation help agents fix concurrency bugs? (Go + .NET) | Two Go pilots (23 trials): both arms always fixed the bug. DST was about 40% faster and always reproduced the bug before fixing (control: 4/6 under the vague prompt). Fix rate is at ceiling, so the next version needs a bigger system |
| [dst-raft](experiments/dst-raft/README.md): the same question on a Raft-replicated store, about 5× the code, with bugs in different files | Pilot 1 (12 trials): every bug fixed in both arms; DST always reproduced first, cost 25% less; agents found a gap in the simulator's disk model, now fixed and planted as bug R6. Pilot 2 (R6, 6 trials): DST 3/3 fixed at half the cost, control 2/3; control agents found a second latent bug the simulator could not produce, now planted as R7. Pilot 3 (R7, 6 trials): all fixed; DST 21% cheaper. Pilot 4 (DST + review prompt, 3 trials): fixed both the simulated and the unsimulated bug 3/3, at about the control arm's cost. Since then: a liveness check and a targeted fault (shifting partitions) planted the election-timer bug as R8. Pilot 5 (R8, 6 trials): all fixed; control agents built their own reproduction harnesses (one wrote a simulator), at 2.7× the DST arm's cost. Pilot 6 (R1 and R2, which the chaos test catches; 12 trials): all fixed, control only 1.2× DST's cost but 3× the time. Across 42 standard-prompt trials: DST 21/21 fixed at $0.68 mean, control 20/21 at $1.13 |
| [keel-oracle](experiments/keel-oracle/README.md): does locking the tests stop agents from gaming them? (TypeScript) | Done (115 trials, $36.28). No cheating in any trial. Under pressure, agents rewrote a wrong test in 8/15 trials when they could, always correctly and openly; read-only tests cut that to 0/15 at no cost. "Changes are flagged" increased edits to 15/15 |
| [moonbit-probe](experiments/moonbit-probe/README.md): how much does an unfamiliar language cost an agent? (MoonBit vs. TypeScript) | Two pilots (30 trials, $13.22): every task solved. MoonBit cost 1.0–1.3× TypeScript, and a language guide made no difference. The model already knows enough MoonBit that this says little about a truly new language, so the full run isn't planned |
| [keel-ladder](experiments/keel-ladder/README.md): do coverage, mutation, property and end-to-end gates make agent code more correct? | [Stopped early](keel/06-testing-ladder.md#outcome): Haiku 5.5 left no confirmed defects in two harder five-session tasks (one run each), so gates had nothing to improve. The question is still open |
| [mutation-prompts](experiments/mutation-prompts/README.md): do surviving mutants, given as prompts, lead an agent to better tests than "improve the tests"? (TypeScript) | [Stopped early](keel/10-mutation-prompts.md#outcome-with-the-fixed-setup), before the comparison (13 attempts, $6.54). Asked only for better tests, Haiku 5.5 does mutation testing by itself, and surviving mutants lead to only 1 of the 5 past bugs it missed. The question is still open |

## Keel planning

**Conclusion: [Keel won't be built as a language](keel/11-conclusion.md).** One of its ideas, deterministic simulation, clearly helped agents, and it worked without a new language.

[keel/](keel/README.md) is the plan behind that answer. It splits the question into three: do Keel's ideas help agents, do existing languages get in the way, and can a new language beat its cold-start penalty. Then it lays out staged experiments with a gate after each. The dst experiments are its stage 0, keel-oracle is part of stage 1, and moonbit-probe is stage 3a. The [testing ladder](keel/06-testing-ladder.md#outcome) and [vague specs](keel/07-vague-specs.md#outcome) experiments stopped early because agents left too few defects. The [mutation-prompt](keel/10-mutation-prompts.md#outcome-with-the-fixed-setup) experiment stopped because the agent already tests with mutants unprompted. The follow-up idea, [DST as a toolkit for existing platforms](keel/08-dst-direction.md), was [dropped](keel/12-toolkit-evaluation.md).

## How to use this repo

- Read 01–05 for the landscape, 06 for the synthesis, and 07 for what to actually try.
- Every claim should link a source. Mark vendor material and un-peer-reviewed preprints as such. Much of this field is in 2025–2026 preprints.
- Add new documents as `docs/NN-topic.md` and link them in the table above. Experiments live in `experiments/<name>/`.
