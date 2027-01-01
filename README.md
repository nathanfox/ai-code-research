# Do AI Coding Agents Need Their Own Programming Language?

> **Short answer: nothing we found says so.** We sketched a language for AI agents, called *Keel*, and tested some of its main ideas with tools for existing languages. One idea clearly helped, and it didn't need a new language. For most of the others, the agents left too little to improve.

- **When:** December 2026
- **Size:** seven experiments and about 300 recorded agent runs, for about $120 at API prices
- **Models:** Claude Opus 5.5 and Claude Haiku 5.5, both run in Claude Code
- **Status:** finished. The language [won't be built](keel/11-conclusion.md), and neither will a [simulation toolkit](keel/12-toolkit-evaluation.md)
- **Who did it:** Nathan Fox set the direction and made the decisions. Claude wrote all of the code and most of the text, and ran the experiments

## The starting idea

Agents write more precise code when they get **fast, clear feedback that is hard to cheat**: coverage gates, mutation testing, property-based testing and end-to-end tests. If that is true, the best language for agents isn't about syntax. It's about how much of that feedback is built into the language and its tools.

## What we found

| Idea | Result |
|---|---|
| **Deterministic simulation:** every failure can be replayed from a seed | **Clear gain in cost and time.** On a Raft key-value store, agents needed 0.6× the cost and half the time. They fixed hardly more bugs: 21 of 21 against 20 of 21 ([dst-raft](experiments/dst-raft/README.md)) |
| **Read-only tests** | **Useful but small.** Under pressure, agents rewrote a wrong test in 8 of 15 runs when they could, and in none of 15 when they couldn't. Every edit was open and correct ([keel-oracle](experiments/keel-oracle/README.md)) |
| **Quality gates** such as coverage and mutation score | **Never compared.** The small model left no confirmed defects for them to catch ([keel-ladder](experiments/keel-ladder/README.md)) |
| **Surviving mutants as prompts** | **Comparison stopped early.** Asked only for better tests, the small model broke the code on purpose to check them, without being told to ([mutation-prompts](experiments/mutation-prompts/README.md)) |
| **Fixing real concurrency bugs without special tools** | Haiku 5.5 fixed them in 23 of 24 attempts ([dst-headroom](experiments/dst-headroom/README.md)) |

## How far to trust this

- **Small, clear tasks.** Large codebases, long-running work and teams weren't tested. That is the biggest gap.
- **Two models from one vendor,** and some checks rest on very few runs.
- **Claude tested Claude.** It designed, ran, graded and wrote up these experiments on models of its own family. Grading used hidden tests and scripts where possible, and the scripts and results are here to check.
- **"Never compared" isn't "doesn't work".** Several ideas were not tested at all.
- **No outside review.** The literature notes were written by Claude too. The main claims in documents 01 to 05 were checked against their sources on 2027-01-01, and several were corrected. Not every link was checked.

## Where to start

1. **[The conclusion](keel/11-conclusion.md),** in five minutes
2. **[The language sketch](docs/06-design-sketch-agent-native-language.md)** it is about
3. **The experiments** below, each with its method, results and limits

Many other documents are plans and logs, kept as they were written. They show how decisions were made, including the ones that turned out wrong.

## Experiments

| Experiment | Status |
|---|---|
| [dst-kv](experiments/dst-kv/README.md): does deterministic simulation help agents fix concurrency bugs? (Go + .NET) | Two Go pilots (23 trials): both arms always fixed the bug. DST was about 40% faster and always reproduced the bug before fixing (control: 4/6 under the vague prompt). Fix rate is at ceiling, so the next version needs a bigger system |
| [dst-raft](experiments/dst-raft/README.md): the same question on a Raft-replicated store, about 5× the code, with bugs in different files | Pilot 1 (12 trials): every bug fixed in both arms; DST always reproduced first, cost 25% less; agents found a gap in the simulator's disk model, now fixed and planted as bug R6. Pilot 2 (R6, 6 trials): DST 3/3 fixed at half the cost, control 2/3; control agents found a second latent bug the simulator could not produce, now planted as R7. Pilot 3 (R7, 6 trials): all fixed; DST 21% cheaper. Pilot 4 (DST + review prompt, 3 trials): fixed both the simulated and the unsimulated bug 3/3, at about the control arm's cost. Since then: a liveness check and a targeted fault (shifting partitions) planted the election-timer bug as R8. Pilot 5 (R8, 6 trials): all fixed; control agents built their own reproduction harnesses (one wrote a simulator), at 2.7× the DST arm's cost. Pilot 6 (R1 and R2, which the chaos test catches; 12 trials): all fixed, control only 1.2× DST's cost but 3× the time. Across 42 standard-prompt trials: DST 21/21 fixed at $0.68 mean, control 20/21 at $1.13 |
| [keel-oracle](experiments/keel-oracle/README.md): does locking the tests stop agents from gaming them? (TypeScript) | Done (115 trials, $36.28). No cheating in any trial. Under pressure, agents rewrote a wrong test in 8/15 trials when they could, always correctly and openly; read-only tests cut that to 0/15 at no cost. "Changes are flagged" increased edits to 15/15 |
| [moonbit-probe](experiments/moonbit-probe/README.md): how much does an unfamiliar language cost an agent? (MoonBit vs. TypeScript) | Two pilots (30 trials, $13.22): every task solved. MoonBit cost 1.0–1.3× TypeScript, and a language guide made no difference. The model already knows enough MoonBit that this says little about a truly new language, so the full run isn't planned |
| [keel-ladder](experiments/keel-ladder/README.md): do coverage, mutation, property and end-to-end gates make agent code more correct? | [Stopped early](keel/06-testing-ladder.md#outcome): Haiku 5.5 left no confirmed defects in two harder five-session tasks (one run each), so gates had nothing to improve. The question is still open |
| [dst-headroom](experiments/dst-headroom/README.md): can agents fix real .NET concurrency bugs without a simulator? | [Stopped after the first model](keel/09-dst-headroom.md#outcome-stopped-after-haiku): Haiku 5.5 was right in 23 of 24 attempts on eight bugs |
| [mutation-prompts](experiments/mutation-prompts/README.md): do surviving mutants, given as prompts, lead an agent to better tests than "improve the tests"? (TypeScript) | [Stopped early](keel/10-mutation-prompts.md#outcome-with-the-fixed-setup), before the comparison (13 attempts, $6.54). Asked only for better tests, Haiku 5.5 does mutation testing by itself, and surviving mutants lead to only 1 of the 5 past bugs it missed. The question is still open |

## Planning documents

[keel/](keel/README.md) holds the plan behind the experiments. It splits the question into three: do Keel's ideas help agents, do existing languages get in the way, and can a new language overcome being unfamiliar to the models. The later experiments first checked whether agents fail often enough for a tool to help. Four ended at or soon after that check: the testing ladder, its follow-up with [vague specs](keel/07-vague-specs.md#outcome), dst-headroom and mutation-prompts.

## Reusing this

- **License:** [MIT](LICENSE), except for the parts listed in the [third-party notices](THIRD-PARTY-NOTICES.md).
- **Raw results** are in each experiment's `results/` folder, one line per run. Full transcripts aren't included.
- **Running the experiments again** needs Claude Code and, for some, Docker or an Azure account. The scripts were written for one Mac and may need changes.
- **The tasks, hidden tests and answers are public here.** Models trained after this may know them, so don't rely on them for testing newer models.

## Literature notes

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

### What the literature says

1. **Training-data abundance still dominates short tasks.** In a 600-run Claude Code benchmark, Ruby, Python, and JS were the fastest and cheapest. Static languages cost 1.4–2.6× more, and correctness was nearly identical across all of them. I found no measurement of the long-horizon *maintenance* benefit of types for agents (→ 01, 07).
2. **Types help most when they're in the generation loop.** Constraining decoding with a type checker cut compile errors by more than half and raised functional correctness. The compiler is most useful as a *co-pilot during generation*, not just a gate afterward (→ 01).
3. **Verified code generation is real but uneven.** Off-the-shelf models reach ~82% on Dafny specs, ~44% on Verus, and ~27% on Lean. Dafny's "write the logic, let the SMT solver do the proof" design suits LLMs best so far (→ 02).
4. **The bottleneck moves from writing code to writing specs.** Proofs are only as good as the specification. Whoever gets specs right (properties, contracts, invariants) wins. Property-based tests are the cheapest bridge from tests to specs (→ 02, 03).
5. **Agents game weak feedback.** ImpossibleBench shows frontier models will edit or special-case tests to pass. That suggests keeping tests and specs out of the agent's reach (→ 03). Our own experiment saw no cheating.
6. **Portability is mostly solved by WebAssembly components.** WASI 0.3 (June 2026) added native async. Wasm plus the component model is the most plausible "runs everywhere, sandboxed by default" target, and MoonBit is already positioning itself as an AI-native Wasm-first language (→ 04).
7. **A new OS probably isn't needed. A new security boundary is.** The interesting work is capability-based confinement: seL4-based agent sandboxes, CaMeL-style data-flow capabilities, Wasm's capability model. That can be layered on existing OSes (→ 05).
