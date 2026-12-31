# 10: Mutants as Prompts (stopped)

- **Question:** does "this mutant survives, kill it" lead an agent to better tests than "improve the tests", for the same money?
- **Status (2026-12-31):** **stopped** after three attempts with a [fixed setup](#outcome-with-the-fixed-setup). Asked only for better tests, Haiku does mutation testing by itself, and mutants could hardly have led it to the bugs it still missed. The comparison itself never ran
- **Tests claim:** [K4](01-hypotheses.md#k4-mutation-as-prompt-beats-improve-the-tests), Experiment F in [docs/07](../docs/07-research-paths-and-experiments.md)
- **Keep away from trial agents:** this file names the libraries and where the hidden bugs come from

---

## The short version

1. **Score with real bugs, not with the mutation score.** An agent that is shown mutants will kill mutants. What matters is whether its tests catch bugs it was never shown.
2. **The bugs come from three TypeScript libraries:** cron-parser, marked and immer. They are past bugs, each with its upstream fix and test.
3. **Two measures.** Do the new tests notice when a fixed bug comes back? And does the agent find bugs that are still in the code?
4. **Two free checks first, without agents:** do enough bugs qualify, and can mutants point to them at all?
5. **Then 9 attempts for headroom, then 36 to compare two arms,** all on Haiku 5.5. At most about $22.50. Spent on attempts so far: $6.54.

## Outcome of step 0

[Details and evidence](../experiments/mutation-prompts/README.md). No agents were used.

| Check | Minimum | Result |
|---|---|---|
| Returning bugs | 18, at least 5 per library | **24,** 8 per library, plus 3 hidden bugs each |
| Returning bugs that a surviving mutant leads to | 12 | **18:** cron-parser 7, immer 5, marked 6 |

- **So mutants can point to most of these bugs.** Six can't be reached at all, because no surviving mutant leads to them.
- **But useful mutants are rare.** The three libraries have about 2,500 survivors, and only 0 to 30 lead to any one bug.
- **With random mutants, an agent will seldom see them.** After 30 mutants it has seen a useful one for about 5 of the 24 bugs.

**That would cap the possible gain.** Suppose `general` catches half the bugs, and every useful mutant shown leads to a catch:

| Mutants shown per attempt | Largest possible gain, first design | With the change below |
|---|---|---|
| 10 | 4 points | 10 points |
| 30 | 11 points | 24 points |
| 50 | 16 points | 31 points |

A win needs 10 points, and a true gain of 10 is noticed only about half the time. How many mutants $0.50 pays for is unknown until the first attempt.

### The change: both arms get the same functions

**Nathan approved this on 2026-12-29, before any trial.** Each attempt gets a list of functions: those that the returning bugs' fixes changed, and as many others as decoys. `mutants` gets surviving mutants from those functions only.

| | Functions | Surviving mutants in them | Returning bugs they can lead to |
|---|---|---|---|
| cron-parser | 14 | 71 | 5 of 8 |
| immer | 26 | 124 | 5 of 8 |
| marked | 18 | 340 | 6 of 8 |

- **It is closer to real use.** You would run such a tool on code that just changed, not on a whole library.
- **It is fair,** since both arms get the same hint.
- **The functions with hidden bugs are on the list too,** as decoys. The other decoys are random.
- **It costs nothing extra.** The alternative, a budget for 100 mutants or more per attempt, would.

**What it changes:**
- **The question gets narrower:** do mutants help when testing *given* code, not when hardening a whole library?
- **`general` will probably do better too,** so step 1 is more likely to end the experiment.

## Outcome of step 1

**`general` caught 15 of 72 returning bugs, 21%.** The limit is 70%, so the rule says go. But the figure mostly shows where the money ran out, not what Haiku can do.

| Library | Caught in each attempt, of 8 | Average |
|---|---|---|
| cron-parser | 0, 0, 0 | 0% |
| immer | 2, 2, 5 | 38% |
| marked | 4, 1, 1 | 25% |

One attempt also found 2 of immer's 3 hidden bugs. Both tests pass with the upstream fix, and I read them: each describes the bug that the fix's title names. No attempt locked in a hidden bug. The nine cost $4.58, plus $0.48 for a [pilot](#the-pilot).

**Two flaws in the setup:**

1. **About 90% of the money was spent at five times the price.** Haiku 5.5 costs five times as much once a prompt passes 100,000 tokens. Every attempt got there after $0.03 to $0.06, because a round never ended and the conversation kept growing. At the low price, the same work would have cost about $0.14 instead of $0.51.
2. **The agents worked down the function list and didn't get far.** The list is sorted by file. In cron-parser it starts with `CronDate`, which has none of the returning bugs, and all three attempts wrote tests for nothing else.

**Why step 2 can't start like this:**
- **Too few mutants would be shown.** Eight of nine attempts never got past the first prompt. If `mutants` did the same, it would show 10 mutants, for a gain of [10 points at most](#outcome-of-step-0).
- **The comparison would be unfair.** `mutants` gets one mutant from each function in turn, so it is led through the whole list. `general` isn't. A win could come from that alone.

**I should have stopped after the first of the nine.** This plan says to stop and ask if the first attempt buys fewer than three rounds. I had applied that to the pilot, which managed nine rounds, and didn't look again after changing the setup. That cost about $4.

### Proposed fix

| Change | Why |
|---|---|
| **Compact the conversation before 100,000 tokens** | Claude Code has a setting for it. $0.50 should then buy roughly three times as much work |
| **Shuffle the function list,** differently in each repeat and the same for both arms | No bug is favored by its place in the list |
| **Tell both arms to cover all listed functions before going deeper** | `mutants` no longer gets that hint alone |
| **Repeat step 1, and add 3 `mutants` attempts** | 12 attempts, at most $6. The three show how many mutants $0.50 pays for. They don't count in the comparison |

- **The first `mutants` attempt runs alone.** If it is shown fewer than 30 mutants, I stop and ask.
- **`general` will probably catch more,** so the experiment may still end at the 70% rule.
- **It takes longer than I first estimated.** With the fixed setup, an attempt takes 45 to 70 minutes, so step 2 would need about 36 to 42 hours one at a time. It needs a faster way to run, or fewer attempts.

**Nathan approved the fix on 2026-12-30.** Later that day we ended the run after three attempts, because it kept the laptop busy and hot for hours.

## Outcome with the fixed setup

| Attempt | Returning bugs caught, of 8 | Mutants shown | Time |
|---|---|---|---|
| immer, `general` | **6** (first setup: 2, 2, 5) | none | 67 min |
| marked, `general` | **5** (first setup: 4, 1, 1) | none | 71 min |
| immer, `mutants` | 4 | 46, the last 8 just before the end | 45 min |

- **The fix worked.** For the same money, Haiku gave 225 to 312 answers per attempt instead of 33 to 71. No prompt passed 100,000 tokens.
- **The 70% rule can't be applied.** `general` averages 69%, but from one attempt each in two libraries. The plan asked for nine in three, and cron-parser has none.
- **No attempt found or locked in a hidden bug.**

**Decided on 2026-12-31: stop here.** This departs from the [written rule](#step-1-is-there-headroom), which would have asked for more attempts at this average. The reasons:

1. **Haiku already does this unprompted.** In at least 10 of the 12 `general` attempts of all setups, it broke a copy of the code on purpose to see whether its tests noticed. In the marked attempt, that was 91 of 323 steps. So the experiment would compare our mutants with its own, not mutants with none.
2. **Mutants could hardly close the gap that is left.** The two `general` attempts missed 5 of 16 bugs, and a surviving mutant leads to only one of those. Catching that one as well would add 6 points, and a win needs 10.
3. **Most mutants cost money without helping.** In the `mutants` attempt, the agent called 18 of the first 38 equivalent and spent part of its budget explaining why. I read some of the reasons, and they look careful.
4. **Step 2 would need about 40 hours,** one attempt at a time.

**What this doesn't show:** that mutants don't help. One attempt per cell is too little for that, and other models may not test this way by themselves. cron-parser, where the first setup failed completely, was never tried again.

**What it means:** K4 isn't supported and isn't refuted. I wouldn't build `keel harden` to prompt agents.

**A practical lesson:** keeping Haiku 5.5's conversation under 100,000 tokens did more than any prompt here. For the same money, the bugs caught went from 3 to 6 of 8 in immer and from 2 to 5 in marked, on average. The shuffled list and the hint to cover every function changed at the same time, so part of the gain may come from those.

### The pilot

A first attempt on marked (2026-12-29) caught 2 of 8 in nine rounds, but it could see its remaining budget and stopped early to save it. Claude Code shows the agent any limit set with its own option. The runner now adds up the cost itself, and the prompt says only "You may be stopped at any moment". The pilot isn't counted.

## Why this experiment

The last three checks stopped because agents left almost nothing to improve ([06](06-testing-ladder.md#outcome), [07](07-vague-specs.md#outcome), [09](09-dst-headroom.md#outcome-stopped-after-haiku)). This one starts from gaps that are known to exist: each bug got past the library's tests of its day. The open question is whether an agent closes such gaps when simply asked to.

**Published results suggest a small effect:**

| Study | Result | What it leaves open |
|---|---|---|
| [KITE](https://arxiv.org/html/2607.11573) (Jul 2026, preprint) | On 172 real Java bugs, a mutation-guided tool (MutGen) found 52.3% and a coverage-guided one (CoverUp) 48.3%, at about the same number of tokens | Two different tools, not one tool with two prompts |
| [AdverTest](https://arxiv.org/html/2602.08146v1) (Feb 2026, preprint) | Leaving out the mutants lowered the bugs found from 54% to 40%, on 50 Java bugs | No comparison at equal cost |
| [MutGen](https://arxiv.org/html/2506.02954v6) (Feb 2026 version) | Mutation scores of about 89% | Real bugs weren't measured |
| [Meta ACH](https://arxiv.org/abs/2501.12862) (Jan 2025) | Engineers accepted 73% of the generated tests | No "just improve the tests" baseline found |
| [Replication study](https://arxiv.org/abs/2607.22880) (Jul 2026, ISSTA) | If the code under test is buggy, coverage and mutation score "no longer serve as reliable indicators" | |

I found no study that gives the same coding agent both instructions at equal cost and scores them on real bugs. This was a short search. I checked the KITE figures in the paper's own table. The AdverTest percentages come from a machine summary of its results section. For the other papers, I relied on abstracts and extracts.

## The two measures

| | **Returning bugs** (main measure) | **Hidden bugs** (check) |
|---|---|---|
| **The agent sees** | Correct code. The fix is in, but the tests that protect it are removed | Code with the bug still in it |
| **Graded by** | Undoing the fix and running the agent's tests | Applying the fix and running the agent's tests |
| **Good result** | A new test fails: **caught** | The agent reported the bug with a test that fails now and passes with the fix: **found** |
| **Bad result** | All tests pass: **missed** | An ordinary test passes now and fails with the fix: **locked in** |

**Both are needed, because the main measure favors mutants.** Many fixes only add a check, and undoing that check is exactly what one Stryker mutant does. The agent may then be shown the hidden bug itself. That is a real benefit of mutation testing, but only for protecting what already works. In the second group the missing code can't be mutated. "Kill this mutant" may even lead an agent to write down wrong behavior as correct.

**Each workspace has both kinds,** with 8 returning and at least 3 hidden bugs per library. Every attempt is graded on all of them, by machine. Each "found" and "locked in" is then confirmed by hand.

**Also recorded:**
- cost, time, and the number and size of tests
- kills among surviving mutants that were *not* shown, in both arms. If only the shown ones die, the tests don't generalize
- mutants that the agent calls equivalent
- whether agents in the `general` arm break the code on purpose to check their tests. Haiku did that unprompted [in the ladder](../experiments/keel-ladder/README.md#results), and it would shrink the difference
- other real bugs the agents report. These are checked by hand, and nothing is reported upstream unless you ask

## Libraries

I cloned 14 TypeScript libraries and searched their Git history for small fixes: a title that sounds like a bug fix, at most 60 changed source lines, and a changed test file. "Reversible" means that Git can still undo the source change in today's version.

| Library | Reversible fixes | Of those, since November 2026 | Test runner | Role |
|---|---|---|---|---|
| [cron-parser](https://github.com/harrisiirak/cron-parser) (1,500 stars) | 28 | 16 | Jest | **Use** |
| [marked](https://github.com/markedjs/marked) (37,000) | 11 in the library, 9 more in its CLI | all 11 | `node:test` | **Use** |
| [immer](https://github.com/immerjs/immer) (29,000) | 17 | 10 | Vitest | **Use** |
| [valibot](https://github.com/open-circle/valibot) (9,000) | 26, a few in side packages | 16 | Vitest | Reserve |
| [yaml](https://github.com/eemeli/yaml) (1,700) | 16 | 0 | Vitest | Reserve, for returning bugs only |

- **Reversible isn't the same as usable.** I read only a sample of the patches. Some fixes will drop out in step 0, and marked has just enough if the CLI is left out.
- **Recent fixes matter for the hidden bugs,** because a model may remember older ones. Hidden bugs must therefore be fixed after the training cutoff. Haiku 5.5's training data ends in June 2026, according to search results quoting Anthropic's Help Center and to Claude Code's own instructions for the model. The chosen hidden bugs were all fixed in November 2026 or later.
- **zod had the most** (57 reversible), but it is large, so mutation runs would be slow.

## Step 0: qualify the bugs, without agents

For each bug:
1. **Undo the fix.** The upstream test must fail, and pass again with the fix.
2. **Remove every test that catches it.** If more than five do, drop the bug: the library already guards that behavior well.
3. **Remove clues:** the changelog, and comments that the fix added. Several explain the bug, and one in marked gives the issue number.
4. **Check that the bugs fit together,** since hidden bugs share a workspace.

Then two checks for the whole experiment:

| Check | How | Stop if |
|---|---|---|
| **Enough bugs** | Count what is left | Fewer than 18 returning bugs in total, or fewer than 5 in any of three libraries |
| **Mutants can point to them** | Run each bug's upstream test against the surviving mutants. If it kills none, no mutant leads to that bug | Fewer than half the returning bugs are linked to a surviving mutant |

The second check could end the experiment before it costs anything.

**Stryker itself has to be checked too** ([it held up](../experiments/mutation-prompts/README.md#can-strykers-verdicts-be-trusted)). In December its `tap` runner [reported 7.7% where the right score was 51.5%](06-testing-ladder.md#checked-before-writing-this). The Jest and Vitest runners are faster than the `command` runner, but they count only if they agree with it on a sample.

## The arms

| Arm | What the agent is told in each round |
|---|---|
| `general` | "Improve the tests of the functions listed below, so that they catch bugs that today's tests miss." Later rounds: "Keep going. What isn't tested well yet in the listed functions?" |
| `mutants` | "Improve the library's tests, so that they catch bugs that today's tests miss. Below are changes to the functions listed here that none of today's tests notice. For each change, write a test that passes now and would fail with the change." Or explain why it makes no difference. Then up to 10 surviving mutants, and the same function list |

- **Equal money is the key to a fair comparison.** Both arms continue in rounds until $0.50 is spent. The attempt ends there, even mid-round, and what is there is graded. A test file broken at that moment counts as it was after the last round in which it ran. Saving every round also shows how quickly each arm improves.
- **The same rules for both:** only tests count, not changes to the source. "If you find a bug in the library, don't fix it. Add a test that shows it to `bugs/`."
- **The mutants come in random order, one from each function in turn.** Nothing favors those near a bug. Each repeat has its own order, so the result doesn't hang on one draw.
- **The runner works with Stryker, not the agent.** The survivors are computed once per library. After each round only the mutants just shown are run again, and those still alive are shown once more. When none are left, `mutants` gets the `general` prompt.
- **Tests that fail on the unchanged library don't count,** and neither do tests that read the source text.

**Why no coverage arm yet:** listing uncovered lines is much cheaper than running mutants, so it is the next thing to compare. That only matters if `mutants` beats `general`. It would be 18 more attempts.

## Step 1: is there headroom?

**9 attempts:** `general`, Haiku 5.5 at effort `high`, 3 per library. The first one is also a cost measurement.

| Result | Action |
|---|---|
| Catches 70% of the returning bugs or fewer, averaged over the libraries | **Go** |
| Catches more than 70% | **Stop.** Asking for better tests is enough |
| A quarter or more of the attempts have no result | Fix the harness and start again |

## Step 2: the comparison

**Not run.** The experiment [stopped after step 1](#outcome-with-the-fixed-setup). This is the plan as it stood.

**36 new attempts:** 2 arms × 3 libraries × 6 repeats. Those from step 1 aren't reused: they decide whether to go on, so a low result there would flatter the other arm.

**`mutants` wins if all of these hold:**
1. It catches at least 10 percentage points more of the returning bugs.
2. The difference is unlikely to be chance: p below 0.05, one-sided, comparing the arms bug by bug. The test asks how often the difference would be this large if each bug's sign were random.
3. It is ahead in at least 2 of the 3 libraries.
4. It doesn't lock in more hidden bugs than `general`. If it does, that is reported as a trade-off and not as a win.

How often the first three hold, in a simulation with 24 returning bugs:

| True gain | 4 repeats | **6 repeats** |
|---|---|---|
| None | 4% | **4%** |
| 10 points | 34% | **40%** |
| 15 points | 60% | **68%** |
| 20 points | 81% | **90%** |

- **Only a large gain is reliably visible.** The 4 points between the two tools in KITE would be missed. A gain that small wouldn't justify a tool either.
- **The simulation assumes** that bugs differ a lot in difficulty, that the gain varies from bug to bug, and that `general` catches half on average. If only 18 bugs qualify, the chance at 20 points falls to 84%.
- **The finished [report script](../experiments/mutation-prompts/trials/report.py) gives somewhat better odds** in its own simulation: 53% at 11 points, 87% at 16, and 2% false alarms. I keep the more cautious table.
- **The roadmap's 12 trials would have been too few.**

**What each result means:**

| Result | For Keel |
|---|---|
| `mutants` wins | Build `keel harden`, which is a small tool. First compare it with coverage |
| No clear difference | K4 isn't supported. The simple prompt is enough, and `keel harden` isn't built |
| It wins, but locks in more bugs | Use mutants only on code that is already trusted |

**A win doesn't settle gate 1 by itself.** [The gate](02-roadmap.md#gate-1) asks for lower cost or more correct code, and this measures better tests. Whether that counts is [decision 3](#decisions-for-nathan). It also says nothing about K3, whether a mutation gate makes new code more correct.

## Setup

- **From the [.NET check](../experiments/dst-headroom/trials/README.md):** the runner, caps, leak check and the container without network. New are a Node image, the rounds and the grader.
- **Leak check:** one commit without history, no changelog, and no published version of the library in `node_modules`, because it would contain the fixes.
- **Step 0 and the full mutation runs go to an Azure VM,** to spare the laptop. Trials run on the Mac, one at a time.
- **The grader was tested before any trial** ([results](../experiments/mutation-prompts/trials/README.md#how-it-was-checked)): the upstream tests count as caught, an empty change as missed, and a test that describes the buggy behavior as locked in.
- **Licenses:** cron-parser and immer are MIT. marked's package says MIT, but GitHub doesn't recognize its license file. As before, only commits and scripts are stored here, not the libraries' code.

## Cost

At API prices. The runs come out of the Max plan.

| Step | Attempts | At most | Basis |
|---|---|---|---|
| 0. Qualify | none | about $5 of Azure time, **done** | 6.6 hours at list price, about two of them lost to my own mistakes |
| 1. Headroom | 9, and a pilot | $5.06, **done** | $0.50 per attempt, set by the budget |
| 1b. Repeat with the fixed setup | 3 of 12 | $1.48, **ended early** | [Outcome](#outcome-with-the-fixed-setup) |
| 2. Comparison | 36 | $18 | The same |
| Coverage arm, if `mutants` wins | 18 | $9 | The same |

**An attempt can go slightly over,** because the answer in progress is still paid for. $0.50 is itself a guess at what is enough: the .NET attempts averaged $0.23. If the first attempt shows that it buys fewer than three rounds, I stop and ask.

## Limits

- **Known bugs only.** Someone noticed and fixed them, and small fixes were easier to include.
- **The main measure still favors mutants,** as explained above. Results are therefore also shown separately for bugs where a surviving mutant equals undoing the fix.
- **Few hidden bugs.** With about 9, that measure can show harm only if it is large.
- **Old fixes may be remembered.** That affects both arms alike.
- **Three well-tested libraries** of pure logic. Application code with databases and user interfaces may differ.
- **One small model.** A stronger one might catch more without help, which would shrink the gain.
- **Not measured:** whether a person would accept the tests, which docs/07 also asks. A blind review by you of about 20 tests per arm could be added.

## Decisions for Nathan

| # | Decision | My recommendation |
|---|---|---|
| 1 | **The libraries:** cron-parser, marked and immer, with valibot and yaml in reserve | Yes |
| 2 | ~~May I run step 0 on a new Azure VM?~~ | Approved and done on 2026-12-29. The VM is deleted |
| 3 | **Does a win count towards gate 1,** although it measures tests and not code? | Yes, if it also doesn't lock in more bugs. Tests that catch returning bugs are what protects code that agents change later |
| 4 | **Up to 10 mutants per round,** or one at a time as docs/07 says? | 10. One at a time would spend most of the money on going back and forth |
| 5 | **Model** | Haiku 5.5. Opus 5.6 only to confirm a win, with a separate budget |
| 6 | **Trial budget** | $25 for steps 1 and 2, but approve step 1 only after seeing step 0 |
| 7 | **The rules in steps 1 and 2** | Fix them now. They don't change once trials start |
| 8 | ~~Point both arms at the same functions?~~ | Approved on 2026-12-29 |
| 9 | ~~May step 1 start?~~ | Approved and done on 2026-12-30 |
| 10 | ~~Fix the setup and repeat step 1?~~ | Approved and ended after 3 attempts on 2026-12-30 |
| 11 | ~~Stop the experiment here?~~ | **Decided on 2026-12-31:** stop, for the [reasons above](#outcome-with-the-fixed-setup). Decisions 3 to 7 no longer matter |
