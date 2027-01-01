# Keel: Planning

- **What:** a plan for finding out whether *Keel*, the agent-native language sketched in [docs/06](../docs/06-design-sketch-agent-native-language.md), is worth building
- **Status (2027-01-01):** **the language question is closed: Keel won't be built as a language.** One of its ideas, deterministic simulation, clearly helped agents, and it didn't need a new language. [11-conclusion.md](11-conclusion.md) has the reasons and the limits of the evidence
  - **Tested:** deterministic simulation (supported), the oracle lock (partly supported), and MoonBit as a cold-start stand-in (pilots only; uninformative about a new language)
  - **Stopped early:** the testing ladder. Agents left no defects in two harder tasks, so gates had nothing to improve ([outcome](06-testing-ladder.md#outcome))
  - **Vague specs:** also stopped at the headroom check, since Haiku left no graded defects with a one-paragraph brief either, [07-vague-specs.md](07-vague-specs.md#outcome)
  - **Dropped:** a deterministic simulation toolkit for existing platforms, [proposal](08-dst-direction.md). Nobody here needs the part that existing tools lack ([evaluation](12-toolkit-evaluation.md))
  - **Headroom check for that:** stopped after its first model. Haiku 5.5 fixed real .NET concurrency bugs in 23 of 24 attempts without help, so the case for the toolkit now rests on cost, speed, and disk and network faults, [09-dst-headroom.md](09-dst-headroom.md#outcome-stopped-after-haiku)
  - **Mutants as prompts:** stopped before the comparison. Asked only for better tests, Haiku does mutation testing by itself, and caught 11 of 16 past bugs in two attempts. Surviving mutants lead to only one of the five it missed, [10-mutation-prompts.md](10-mutation-prompts.md)
  - **Written, won't be built:** the Keel-lite spec
- **Started:** 2026-12-22

---

## The question, split into three

"Does Keel make sense?" is really three questions. Each one is cheaper to answer than the next, and each only matters if the one before it comes out yes.

| # | Question | If no | Answered by |
|---|---|---|---|
| 1 | **Do Keel's ideas improve agent outcomes?** Oracle lock, assurance ladder, mutation-as-prompt, structured diagnostics, deterministic simulation, contracts as syntax | Keel has no reason to exist. Write up the negative result | Experiments on existing languages, with Keel's features added as tooling (a "profile") |
| 2 | **Do existing languages get in the way?** Can a profile on TypeScript, Go or Rust deliver those ideas, or does the host language keep undermining them? | Keel should be a toolchain and profile, not a language. That is still a useful result | A friction log kept during the stage 1 experiments, plus an audit that deliberately tries to break each guarantee |
| 3 | **Can a new language beat its cold-start penalty?** Agents have never seen Keel. Does a short spec in context, plus good compiler errors, get them close enough? | The language loses to its own profile. Ship the toolchain | A small probe language, *Keel-lite*, compiled to TypeScript and raced against the TypeScript profile on the same tasks |

Keel *the language* makes sense only if all three are yes. Keel *the toolchain* makes sense if question 1 is yes. That ordering follows docs/06 §4's own recommendation: prototype the profile first.

## Stages at a glance

**Ended during stage 1 on 2027-01-01** ([conclusion](11-conclusion.md)). Stage 2 and Keel-lite (3b) weren't done. This is the plan as it stood.

Details, effort and gates are in [02-roadmap.md](02-roadmap.md).

| Stage | Work | Gate to continue |
|---|---|---|
| 0. Done | Deterministic simulation tested in Go ([dst-kv](../experiments/dst-kv/README.md), [dst-raft](../experiments/dst-raft/README.md)) | Passed: supported |
| 1. Profile experiments | Build a Keel profile on one host language and test its features one at a time (docs/07 experiments C, B, F, G, then A). C is done | At least two features give a clear, repeatable gain |
| 2. Friction analysis | Find where the host language breaks Keel's guarantees, and whether that changes outcomes | Gaps exist that matter and that better tooling can't close |
| 3. Language probe | (a) MoonBit as a cheap stand-in, then (b) Keel-lite vs. the profile | Keel-lite is close to the profile on cost and better on something that matters |
| 4. Decision | Write the case for or against a full language, with its cost | Your call |

Stage 3a (MoonBit) and the Keel-lite spec can start early as a side track: the cold-start question doesn't depend on stage 1's results, only the decision does.

## What we already know

Stage 0 is the first Keel feature tested as a profile. docs/06 §2.4 makes determinism a language guarantee. The dst experiments got it in Go through code seams plus a lint (`detlint`) that rejects ambient time, randomness and goroutines.

Across 42 standard-prompt trials on a Raft store, agents with the simulator fixed 21/21 bugs at 0.6× the cost and half the time of agents with only a chaos test. On the one bug that reading the code couldn't find (R8), the gap was 2.7× in cost and 3.9× in time.

Two points from that work matter for Keel:

- **The feature worked as a profile.** The lint was enough to keep agent-written code deterministic. Nothing in 45 trials needed language-level enforcement, which is weak evidence against question 2 for this feature.
- **The value was in the harness, not the syntax.** What helped agents was a seeded failure they could replay. That's a toolchain property: `keel replay <seed>` in docs/06 §3.

## Documents

| Doc | Contents |
|---|---|
| [01-hypotheses.md](01-hypotheses.md) | Keel broken into testable claims: what each one predicts, what would disprove it, and the evidence so far |
| [02-roadmap.md](02-roadmap.md) | Stages, deliverables, rough effort and cost, gates, and lessons carried over from the dst experiments |
| [03-language-probe.md](03-language-probe.md) | Keel-lite: what's in and out of it, how it would be built, a sample program, and how to measure the cold-start penalty |
| [04-prior-art.md](04-prior-art.md) | Existing languages and tools that already do parts of Keel, and the "why not just use X?" question for each |
| [05-moonbit-probe.md](05-moonbit-probe.md) | Stage 3a plan: tasks, arms, metrics, toolchain and cost for the MoonBit cold-start check |
| [06-testing-ladder.md](06-testing-ladder.md) | Experiment B: harder tasks, a headroom check, then gates vs. no gates vs. a review prompt. Stopped at the headroom check |
| [07-vague-specs.md](07-vague-specs.md) | Do agents leave defects when a spec leaves things out, and what catches them? Stopped after step 1: no graded defects |
| [08-dst-direction.md](08-dst-direction.md) | Proposal: a DST toolkit for existing platforms, language ideas not explored yet, and what Spaghetti Bench can and can't be used for |
| [09-dst-headroom.md](09-dst-headroom.md) | Do agents still fail to fix real .NET concurrency bugs? Eight qualified bugs, a second tool (PawPrint), and the result. Stopped after Haiku 5.5: 23 of 24 attempts correct |
| [10-mutation-prompts.md](10-mutation-prompts.md) | Experiment F, stopped after the headroom check, no comparison: surviving mutants as prompts against "improve the tests", at equal cost, on past bugs of three TypeScript libraries |
| [11-conclusion.md](11-conclusion.md) | **The answer:** what was found, why the language question is closed, how far the evidence goes, and what would reopen it |
| [12-toolkit-evaluation.md](12-toolkit-evaluation.md) | Is a simulation toolkit worth building? Who would use it, and what already exists. Decided: no |
| [spec/](spec/keel-lite-v0.md) | The Keel-lite v0 spec (both editions), its [design decisions](spec/decisions.md) and [reference examples](spec/examples/README.md) |

## Decisions for you

**None open.** Points 2 to 4 no longer matter, since the language question is [closed](11-conclusion.md). A simulation toolkit was considered separately and [dropped](12-toolkit-evaluation.md).

1. **Host language for the profile.** Decided 2026-12-23: TypeScript. See [02-roadmap.md](02-roadmap.md#host-language).
2. **Whether to run the language probe early** as a side track, or strictly after stage 2. In practice, early: 3a's pilots are done and the Keel-lite spec is written. The compiler waits for gate 1. See [02-roadmap.md](02-roadmap.md#stage-3-language-probe).
3. **Keel-lite's compile target.** TypeScript (recommended) or Wasm. See [03-language-probe.md](03-language-probe.md#how-it-would-be-built).
4. **Budget per stage.** Trial costs from the dst work are in [02-roadmap.md](02-roadmap.md#effort-and-cost).
