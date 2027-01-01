# 11: Conclusion on Keel the Language

- **Question:** is *Keel*, the agent-native language sketched in [docs/06](../docs/06-design-sketch-agent-native-language.md), worth building?
- **Decided on 2027-01-01:** **no. The language question is closed**
- **Still open:** whether to build a deterministic simulation toolkit for existing platforms, [08](08-dst-direction.md). It doesn't need a new language
- **Evidence from:** seven experiments, 2026-12-21 to 2026-12-31, with Claude Opus 5.5 and Haiku 5.5

---

## The short version

1. **One of Keel's ideas clearly helped agents:** deterministic simulation. It made them cheaper and faster, and hardly more correct.
2. **That idea worked without a new language.** In Go, code seams and a lint were enough.
3. **The other ideas we tried had little to improve.** In our tasks, agents left almost no defects, and no cheating was seen.
4. **So nothing we found justifies a language,** which would take months to years. This isn't proof that the ideas are useless: several were never tested.

## What was found

| Idea | Experiment | Result |
|---|---|---|
| Deterministic simulation (K1) | [dst-kv](../experiments/dst-kv/README.md), [dst-raft](../experiments/dst-raft/README.md), Opus 5.5 | **Clear gain in cost and time.** On the Raft store: 0.6× the cost, half the time, 21 of 21 bugs fixed against 20 of 21. On the small key-value store: about 40% faster, but only about 15% cheaper |
| The same, on real bugs | [dst-headroom](09-dst-headroom.md), Haiku 5.5 | Without a simulator, 23 of 24 attempts fixed real .NET concurrency bugs. Little room for more correctness |
| Locked tests (K2) | [keel-oracle](../experiments/keel-oracle/README.md), Opus 5.5 | **Useful but small.** Under pressure, read-only tests cut agents' test edits from 8 of 15 attempts to 0 of 15, at no cost. All the edits were open and correct, and nobody cheated in 115 attempts |
| Quality gates (K3) | [keel-ladder](06-testing-ladder.md#outcome), [vague specs](07-vague-specs.md#outcome), Haiku 5.5 | **Not compared.** Agents left no graded defects, even from a one-paragraph brief |
| Mutants as prompts (K4) | [mutation-prompts](10-mutation-prompts.md#outcome-with-the-fixed-setup), Haiku 5.5 | **Not compared.** Haiku does mutation testing by itself, and our mutants led to 1 of the 5 past bugs it missed |
| An unfamiliar language (L2) | [moonbit-probe](../experiments/moonbit-probe/README.md#pilot-results), Opus 5.5 | **Says little.** MoonBit cost 1.0 to 1.3× TypeScript, but the model already knew it |

**Never tested:** structured diagnostics (K5), contracts next to the code (K6), declared effects (K7), constrained decoding (K8) and hashed dependencies (K9).

## The three questions

The [plan](README.md#the-question-split-into-three) said a language makes sense only if all three answers are yes.

| # | Question | Answer |
|---|---|---|
| 1 | Do Keel's ideas improve agent outcomes? | **One does.** The plan asked for two |
| 2 | Do existing languages get in the way? | **Not that we saw.** Only determinism was looked at, in Go. The planned audit of the guarantees wasn't done |
| 3 | Can a new language beat its cold-start penalty? | **Unknown.** Keel-lite was specified but never built |

**This is a judgment, not a rule firing.** [Gate 1](02-roadmap.md#gate-1) says to continue with two clear gains and to stop with none. We have one, and its cost gain passed the required 20% only on the Raft store. The experiments still open either look like a null result (K5) or cost far more (the long-horizon Experiment A, roughly $250–750 for the full run), and even a good result would more likely support a toolchain than a language.

## Why there was so little to improve

Keel assumes that agents need a much better feedback loop than today's tools give them. In these tasks they mostly built that loop themselves:

- **They tested their own tests** by breaking the code on purpose, without being asked (keel-ladder, mutation-prompts). In keel-ladder they also wrote randomized model tests.
- **They wrote their own small deterministic tests** when they had no simulator, and once a whole simulator (dst-raft).
- **They reported wrong tests** instead of hiding them (keel-oracle).

What a tool can still do is make that loop cheaper and faster. That is where the simulator won, most clearly on the bug that was hardest to see by reading: without it, agents paid 2.7× as much and took 3.9× as long.

## How far this can be trusted

- **Our tasks are small and clear.** Large codebases, work over months and teams of people weren't tested. This is the biggest gap, and Experiment A was meant to fill it.
- **Two models from one vendor.** The four checks that stopped early used only Haiku 5.5, some with very few attempts: one run per task in the testing ladder, and three in the repaired mutation setup.
- **"Not compared" isn't "doesn't work".** Three comparisons never ran because there was too little to improve.
- **The bugs in dst-kv and dst-raft were planted by us,** three of them after agents had found the real thing in our code. The simulator's gain hasn't been measured on real bugs.

## What is worth keeping

- **Use read-only tests** when a person should decide about a wrong test. Telling agents that "changes are flagged" raised edits from 8 of 15 to 15 of 15.
- **Check for headroom first.** Trying the plain agent before building a comparison ended four experiments cheaply, for between $1.53 and $6.54 each in agent attempts.
- **Keep Haiku 5.5's conversation under 100,000 tokens.** Longer prompts cost five times as much per token. Staying below came with about twice as many bugs caught for the same money ([details](10-mutation-prompts.md#outcome-with-the-fixed-setup)).
- **Reusable material:** the Raft simulator, eight graded .NET concurrency bugs, 49 past bugs in three TypeScript libraries, and the isolated trial setups.

## What would reopen the question

- **A tool keeps failing because of the host language,** in a way no lint or library can fix, and that changes results.
- **Agents turn out to leave many defects in long-running work on large codebases,** and one of Keel's ideas demonstrably helps there.

## What happens to the parts

| Part | Status |
|---|---|
| Keel-lite [spec](spec/keel-lite-v0.md) and [probe](03-language-probe.md) | Kept as a record. The compiler won't be built |
| The TypeScript profile (`keel-ts`), `keel assure`, `keel harden`, `keel check` | Not built, no plan to |
| Experiments A, D and G | Not planned |
| Simulation toolkit | To be evaluated next in this repo. If it's worth building, it gets its own repo |
