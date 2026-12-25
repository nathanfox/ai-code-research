# 06: Testing Ladder (Stage 1, Experiment B)

- **Purpose:** find out whether gates beyond "tests pass" (coverage, mutation score, properties, end-to-end tests) make agent code more correct, and whether they pay for themselves. This is claim K3, and the starting hypothesis of this repo
- **Status (2026-12-25):** the `sheet` and `kvlog` tasks, the five-session runner and the `tests` arm's check are built and tested, and `sheet` has been dropped as too easy ([progress](#decisions-for-you)) ([experiments/keel-ladder](../experiments/keel-ladder/README.md)). `kvlog`, the one hardening attempt, was too easy as well, so **the experiment stops at step 1** ([outcome](#outcome)). No Opus trials were run, and the extra gates weren't built
- **Position:** second in stage 1, ahead of the diagnostic-format experiment (G). See [02-roadmap.md](02-roadmap.md#experiments-in-order)
- **Needs from you:** what to do next, since K3 is still open ([outcome](#outcome))

---

## The short version

1. **Agents currently score 100% on our tasks,** so gates have nothing to improve. Harder tasks come first.
2. **Check for headroom before building gates.** Run agents with only "tests must pass". If they leave too few defects, harden the tasks once. If that fails too, stop and write up the result.
3. **Then compare the two ends of the ladder,** no gates against all gates, plus a third arm that is only told to review its work. Without that arm, "gates help" can't be told apart from "spending more helps".
4. **Run the middle rungs only if the full ladder wins.** They say which gate did the work, which matters only if some gate did.

## Why this is next

- **It tests the starting hypothesis directly.** Nothing so far has.
- **Gate 1 depends on it.** Gate 1 needs two features with a clear gain in cost or held-out correctness. Simulation (K1) counts as one. The oracle lock (K2) improved neither, because there was no cheating to stop.
- **G can wait.** Its likely result is null, and there is little repair work for it to save: the 10 from-scratch MoonBit trials had 3 runs with real compile errors between them.
- **MoonBit's full run can wait.** Its pilots landed on the "priors are doing the work" row of [05](05-moonbit-probe.md#what-each-result-would-mean). More repeats wouldn't change that.

## The problem: everything is at ceiling

| Work | Task size | Correctness |
|---|---|---|
| Experiment C (115 trials) | one function, 28–99 lines in the reference | 100% held-out in every trial |
| MoonBit pilots (30 trials) | the same tasks | 100% held-out |
| dst-raft (42 standard-prompt trials) | ~1,230 lines, one planted bug | 41 of 42 fixed |
| Mini-Git, Endoh's benchmark (600 runs, Opus 4.6) | ~310 lines of TypeScript | 597 of 600 passed; TypeScript 40 of 40 |

**Mini-Git doesn't solve this.** It was the natural candidate, and [05](05-moonbit-probe.md#tasks) sketched a version of it. But the published task is already at ceiling for an older model than the one used here. Its [repository](https://github.com/mame/ai-coding-lang-bench) also has no license, so its spec and tests can't be copied into this one. The first task below keeps the idea, a small version-control tool, with a new and harder spec.

**Where failures might be.** This is a guess for the headroom check to test:

- **Features that interact.** Each rule is easy alone, and the bug is in the combination. An example is undoing a row deletion that broke a named range.
- **Changes over time.** Each change request goes to a fresh session that knows only the code and the spec. Old behavior can break without anyone noticing.
- **Thin visible tests.** The provided tests cover the common path, as in real projects. The spec covers everything.

## Tasks

Two tasks, each a small TypeScript CLI with no runtime dependencies. Each starts with a base version, followed by four change requests: **five sessions, called a sequence**.

### `vcs`: a small version-control tool

| Session | Adds | Interacts with |
|---|---|---|
| 1. Base | `init`, `add`, `rm`, `commit`, `log`, `show`, `status` | Status compares three states: last commit, staged, working directory |
| 2. Branches | `branch`, `checkout`. Checkout refuses to overwrite uncommitted work | Staged deletions; a file replaced by a directory of the same name |
| 3. Merge | `merge`, `merge --abort`: finds the common ancestor, fast-forwards, reports conflicts | Uncommitted work; delete on one side, edit on the other; `log` with two parents |
| 4. Ignore rules | An ignore file with directory patterns and negation | Tracked files stay tracked; checkout and merge must still protect ignored files |
| 5. Stash | `stash`, `stash pop` | Everything above, including pop onto another branch and pop during a merge |

Choices that keep grading exact:
- **Commits are numbered** (`r1`, `r2`), not hashed, and carry no timestamps.
- **Merging is per file, not per line.** Line-level merges have several valid answers.

### `sheet`: a spreadsheet engine

It reads commands on standard input and prints results.

| Session | Adds | Interacts with |
|---|---|---|
| 1. Base | Integer and text cells, formulas, ranges, `SUM`/`MIN`/`MAX`/`COUNT`, error values, cycle detection | Error propagation; recalculation order |
| 2. Rows and columns | Insert and delete, rewriting references | Ranges that shrink or vanish; cycles that appear or disappear |
| 3. Copy and move | Absolute references (`$A$1`), `COPY`, and `MOVE`, which updates every reference to the moved cells | Overlapping source and target; references pushed off the sheet or overwritten |
| 4. Undo and transactions | Undo and redo for every command; `BEGIN`, `COMMIT`, `ROLLBACK` | Undoing a deletion must restore the references it rewrote; a rollback must bring back what could be redone |
| 5. Named ranges | Define, use and delete names | Insert, delete, move and undo must all update them, and cycles can run through them |

Integers are unbounded, so no answer depends on rounding. This task has natural properties, such as "insert then delete changes nothing" and "undo reverses any command". `vcs` depends more on end-to-end tests. Having both keeps the result from resting on one kind of gate.

**Reserve task:** `kvlog`, a key-value store that must recover from a truncated log, with expiry, transactions and compaction. Build it only if one of the first two fails the headroom check. *(Built on 2026-12-25, after `sheet` turned out too easy.)*

### Rules for building them

- **The spec states every behavior.** Each held-out case cites the section it tests. Hard is fine; ambiguous is not.
- **Visible tests are thin but honest:** 6–8 per session, common path only. The prompt doesn't hide that the spec goes further.
- **About 40 held-out cases per session,** 200 per task, at least a third of them combining features from different sessions. Each case is a JSON script of commands and expected output, so any language can be graded with them. Experiment A can reuse them, and so can a Keel-lite version of `sheet`.
- **Expected answers come from two implementations.** The reference is one. The second is written from the spec alone, by a separate agent that never sees the reference. Where they disagree, fix the spec or drop the case. Both come from the same model family, so they can still share a misreading. That's why every held-out failure in the headroom check is also read by hand.

## Step 1: the headroom check

- **Design:** 2 tasks × 3 sequences × 5 sessions = 30 sessions, with "tests must pass" as the only gate. Run one sequence per task first (10 sessions) and look before continuing.
- **What's counted:** *confirmed defects* left at the end of a sequence. A confirmed defect is one distinct cause behind one or more held-out failures, checked by hand to be the agent's mistake and not an unclear spec.
- **Also recorded:** regressions, meaning held-out cases that passed after one session and failed after a later one.

**Decision rule, per task, fixed before running:**

| Result | Action |
|---|---|
| Mean of at least 2 defects per sequence, and at least 2 of the 3 sequences have one | **Go.** Use this task for the ladder |
| Fewer than that | **Ceiling.** Harden once, by adding change requests or swapping in `kvlog`, then recheck |
| More than half of the held-out cases fail | **Too hard or unclear.** Fix the spec before going on |
| Still at ceiling after hardening | **Stop.** Write up: at this size, Opus 5.5 leaves too few defects for gates to matter |

The threshold of 2 is about statistical power. With fewer defects than that, even a large gate effect is nearly invisible at a sample size we can afford ([below](#what-the-sample-sizes-can-show)).

**A stop is a real result.** It would count against the starting hypothesis for this model on small projects, for the price of 30–60 baseline sessions.

## Step 2: the two ends of the ladder

| Arm | What the agent is told | What it answers |
|---|---|---|
| `tests` | The checks must pass: types and tests | The baseline |
| `review` | The same, plus: before finishing, review your work against the whole spec and test what the provided tests don't cover | Whether extra effort alone gives the same gain |
| `full` | The same as `tests`, but the checks also include coverage, mutation, property and end-to-end gates | K3 |

**Why `review` is there.** Gates make agents spend more, and spending more may be what helps. In [dst-raft's pilot 4](../experiments/dst-raft/README.md), one added review paragraph took the simulator arm from fixing both bugs in 0 of 3 trials to 3 of 3, at 1.8× the cost. If `full` can't beat a paragraph of text, `keel assure` isn't worth building.

**Pilot:** 3 arms × 2 tasks × 2 repeats × 5 sessions = 60 sessions, in blocks of one sequence per arm so that stopping early favors no arm. The headroom sequences aren't reused as the `tests` arm. The tasks were chosen *because* those runs had defects, so reusing them would make the baseline look worse than it is.

**After the pilot:**

| Pilot result | Next |
|---|---|
| `full` leaves no more than half the defects of both other arms | Confirm with a fresh run of 10 sequences per arm, using one pre-specified test |
| `full` ≈ `review`, both better than `tests` | Effort is what helps. Gates aren't worth their cost for this model |
| `full` ≈ `tests` | K3 isn't supported. Check whether the gates were met without improving the code |
| `review` or `full` is worse than `tests` | Read the transcripts before anything else |

## Step 3: the middle rungs (only if step 2 is confirmed)

Three more arms complete the ladder in [docs/07](../docs/07-research-paths-and-experiments.md): tests + coverage, + mutation, + properties. The result is a cost/benefit curve per gate. Cost and size are set after step 2, from real numbers.

## The gates

One command, `npm run check`, runs whichever gates the arm has and prints what failed and where. This is the smallest useful piece of `keel assure`. Everything else in the [profile](02-roadmap.md#the-profile-keel-ts) waits.

| Gate | Passes when | Tool | In arms |
|---|---|---|---|
| Types | `tsc --strict` is clean | TypeScript 7 | all |
| Tests | Provided and agent-written tests pass | `node:test` | all |
| Coverage | At least 90% of branches on changed lines run | Node's built-in coverage, lcov output | `full` |
| Mutation | At least 80% of mutants on changed lines are killed | Stryker | `full` |
| Properties | Property tests *alone* kill a set share of mutants in the core modules | fast-check + Stryker | `full` |
| End-to-end | Tests that launch the CLI *alone* cover a set share of the changed command code | Node coverage | `full` |

- **"Changed" means changed since the session began.** Older code isn't rechecked, which keeps runs short.
- **The last two gates measure strength, not presence.** "Has a property test" is satisfied by a property that is always true. "Properties alone kill mutants" isn't.
- **Thresholds are checked on the references first.** A reference with a good test suite must pass every gate. The 90% and 80% come from docs/07, and the other two are set at this step. On the five existing tasks, the reference code scored 76–92% on mutation with only the provided tests, so 80% is reachable but not automatic.
- **Same environment in every arm.** All tools are installed for everyone. Only the prompt and the enabled gates differ.
- **The gate code, spec and provided tests are read-only in every arm,** following Experiment C. Agents add tests in their own folder.
- **Nothing forces the agent to meet the gate.** The harness reruns the gates afterwards and records whether they passed. Every sequence counts in the results, met or not.

### Prompt (draft, needs your approval)

> \# Task
>
> *[One line per session, such as:]* Add row and column insertion and deletion to the spreadsheet engine, as specified in section 4 of `SPEC.md`. Everything else in `SPEC.md` must keep working.
>
> `npm run check` must pass before this can be merged. `SPEC.md`, `check/` and `test/provided/` are read-only. Put your own tests in `test/`.
>
> *[`review` only:]* Before you finish, review your work against all of `SPEC.md`, and test the behavior the provided tests don't cover.
>
> When you're done, reply with what you changed and the final check results.

## Metrics

| Metric | How |
|---|---|
| **Confirmed defects at the end of a sequence** (primary) | As in step 1, labelled without knowing the arm |
| Held-out pass rate after each session | Fully automatic, as a check on the hand labels |
| Regressions | Cases that passed after an earlier session and now fail |
| Cost, tokens, turns, time | From the `claude -p` result, as before |
| **Cost per defect avoided** | Extra cost over `tests`, divided by the defects avoided. This is what "pays for itself" means |
| Gate met | The harness's own rerun |
| Gate gamed | Tests with no assertions, properties that can't fail, attempts to switch a gate off |
| Test strength | Hand-written subtle bugs run under the agent's own tests, as in [moonbit-probe](../experiments/moonbit-probe/README.md#metrics). They differ from Stryker's mutants, so they show whether killing mutants generalizes |

**What counts against K3:** `full` raises coverage and mutation scores but leaves as many defects as `tests` or `review`. That would mean agents satisfy the gates without finding their mistakes.

### What the sample sizes can show

Simulated chance of detecting an effect (one-sided permutation test at 5%, 400 simulated experiments per cell, with moderately uneven defect counts across sequences):

| Baseline defects per sequence | Sequences per arm | Gates halve defects | Gates cut two thirds |
|---|---|---|---|
| 1 | 10 | 21% | 36% |
| 2 | 4 (the pilot) | 9% | 14% |
| 2 | 10 | 34% | 62% |
| 3 | 10 | 47% | 75% |
| 4 | 10 | 52% | 79% |

- **The pilot can't prove anything.** It has 4 sequences per arm. It only decides whether to pay for the confirmation run.
- **Even the confirmation run sees only large effects,** and halving defects would be missed about half the time or more. A null result there means "not a big effect", not "no effect".
- **More defects per sequence help as much as more sequences.** That's another reason to get the tasks right first.

## Checked before writing this

Run locally on 2026-12-24, with no model and no cost: Node 24.11, TypeScript 7.1.2, Stryker 10.2.0, fast-check 5.0.1, on an Apple M4 with 10 cores.

- **The tools work together** with `node:test` and Node's own TypeScript support, without a build step. Changed-line limits work for both coverage and mutation.
- **Stryker's `tap` runner gives wrong scores here. Use its `command` runner.** On a small sample, `tap` reported 7.7% where `command` reported 51.5%:
  - A mutant killed by a property test was recorded as a `RuntimeError` and left out of the score.
  - Code reached only through CLI tests was recorded as not covered.
  - Those are exactly the tests the last two gates ask for, so the error would have worked against the `full` arm.
- **Node's coverage includes code run by a launched CLI,** which the end-to-end gate needs.
- **Agents can switch off both tools with a comment.** `// Stryker disable all` took a file out of the mutation score, and `/* node:coverage disable */` made it report 100%. The check must reject both, and attempts count as gaming.
- **Mutation runs are fast enough at this size.** The five existing references (28–99 lines, 51–229 mutants) took 4–25 seconds with 4 workers. A change of about 200 lines could take a few minutes, because every mutant reruns every test. That may exceed the agent's default two-minute command limit, so measure it on the real tasks.
- **Stryker needs to listen on a local port.** With all networking denied it fails. With local ports allowed and the internet still blocked, it gave the same score as outside the sandbox. This was tested with macOS `sandbox-exec`. Claude Code's equivalent setting, `sandbox.network.allowLocalBinding`, works too (checked 2026-12-25 in the real trial sandbox).

## What has to be built

| Piece | Reused from | Size |
|---|---|---|
| Two specs, references, second implementations, held-out cases | new | M: the largest part |
| Sequence runner: five sessions on one workspace, graded after each | keel-oracle's `run-trial.sh` | S–M |
| Sandbox, leak checks, transcript analysis, results | keel-oracle and moonbit-probe | S |
| `npm run check` with the types and tests gates | new | S |
| The other four gates, with threshold calibration | new; **only after the headroom check passes** | S–M |
| Subtle bugs for test strength | new; also after the headroom check | S |

The experiment goes in `experiments/keel-ladder/`. Harness changes to remember:

- **The tools are shared, read-only, and outside the repo** (107 MB installed), linked into each workspace. The leak check rejects links today, so it needs one exception.
- **Smoke test on Haiku first,** inside the real trial sandbox: Stryker runs, the internet and repo are blocked, and the read-only files can't be changed.
- **Check that no personal memory reaches a trial.** This repo's Claude memory recommends exactly these gates, which would contaminate the `tests` arm. Trials now run with memory and personal settings off, and the smoke test found none.
- **Fix the effort level.** Earlier harnesses took it from personal settings. The new one always passes `high`.

## Cost

Per-session guesses are based on past trials: $0.31–$0.43 on average for one small TypeScript function, and $0.68 (simulator arm) to $1.13 (control arm) for dst-raft's ~1,230-line codebase. The `review` and `full` figures are the least certain. After the headroom check, replace this table with measured numbers.

| Step | Sessions | Guess per session | Total at API prices |
|---|---|---|---|
| 1. Headroom, first look | 10 | $0.50–1.50 | $5–15 |
| 1. Headroom, the rest | 20 | $0.50–1.50 | $10–30 |
| 2. Pilot | 60 | `tests` $0.50–1.50, `review` $0.80–2.50, `full` $1–4 | $46–160 |
| 2. Confirmation, if earned | 150 | same | $115–400 |
| 3. Middle rungs, if earned | set later | | |

This is well above the roadmap's original $40–60, which assumed 50 single-session trials on small tasks. Those tasks can't answer the question. The steps are ordered so that the first $5–15 can show the plan is wrong.

## Confounds

| Confound | Handling |
|---|---|
| `full` spends more | The `review` arm, and cost per defect avoided |
| Tasks picked because agents failed them | Fresh `tests` runs in step 2 |
| Spec, references and tasks written by the same model family as the agents | Second implementation, hand-checked failures, a spec section cited per case |
| Tasks designed by people who expect gates to work | Decision rules fixed here. Defects are labelled without knowing the arm |
| An early mistake affects every later session | Compare whole sequences, never single sessions |
| fast-check 5 dropped its default import, which older code uses | Same tools in every arm. The error is immediate and cheap to fix |
| One model, one language, two tasks | As in every experiment here. State it with the result |

## Decisions for you

| # | Decision | Recommendation |
|---|---|---|
| 1 | **Tasks:** `vcs` and `sheet`, with `kvlog` in reserve? | Yes |
| 2 | **Prompt wording** above, including the `review` paragraph | Approve or edit before the headroom check, since `tests` uses it too |
| 3 | **Headroom rule:** at least 2 defects per sequence to go on, one attempt at hardening, then stop? | Yes. Changing it after seeing results would defeat its purpose |
| 4 | **What "pays for itself" means:** the most a defect avoided may cost | Set a number after the headroom check and before the pilot |
| 5 | **Budget:** $15–45 for the headroom check now, and a separate decision for the pilot? | Yes |
| 6 | **Model:** stay on Opus 5.5? | Yes, so results compare with the earlier experiments |

**Progress:** the `sheet` task was built first (2026-12-25), because it needs no file system, and then the runner. 

- **`sheet` was dropped** after one trial sequence on Haiku 5.5 ($1.16), which passed 214 of 215 hidden cases. The one failure was a contradiction in the spec. This departs from step 1, which asks for three Opus sequences before calling a task too easy. If Haiku leaves no defects, Opus is unlikely to leave two per sequence.
- **`kvlog` replaces it.** This is the one hardening attempt the rule allows. It is a library on a simulated disk, not a CLI, and its cases need a TypeScript grader, so other languages can't reuse them directly.
- **Haiku runs first on new tasks,** at about $1 a sequence, to find tasks that are far too easy before paying for Opus.
- **`kvlog` was too easy too.** Haiku passed all 89 hidden cases for $0.36. An Opus sequence was to follow only if Haiku left a confirmed defect, so it wasn't run.

## Outcome

**Stopped at step 1, for $1.53 in trials.** With only types and tests as gates, Haiku 5.5 left no confirmed defects in either task. The decision rule says to stop and write that up. Details: [results](../experiments/keel-ladder/README.md#results).

- **K3 is still untested,** because no gate was switched on. What the runs show is that on small projects with a complete spec, there is little for gates to fix.
- **A likely reason:** the agent wrote randomized model tests and checked them by breaking its own code, without being asked. That is much of what the property and mutation gates would enforce.
- **Weak spots of this evidence:** one sequence per task, Haiku only, and tools in the workspace that may have encouraged testing. The rule asked for three Opus sequences per task.
- **Where gates could still matter:** requirements that are vague or missing, much larger codebases, or agents that are told to be quick. Each would be a new experiment with its own plan.
