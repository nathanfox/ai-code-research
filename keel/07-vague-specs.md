# 07: Vague Specs (Stage 1, stopped after step 1)

- **Question:** when a spec leaves things out, do agents leave defects? If they do, what catches them: gates, a review, or being asked what's missing?
- **Status (2026-12-26):** stopped after step 1. Haiku left no graded defect with the short brief ([outcome](#outcome))
- **Follows:** the [testing ladder](06-testing-ladder.md#outcome), which stopped because agents left no defects when the spec was complete
- **Graded behaviors:** 33, reviewed ([list](../experiments/keel-ladder/vague-specs/README.md))

---

## Outcome

**Haiku 5.5 filled the gaps by itself.** Three sequences with the brief and three with the full spec all passed 70 of 70 hidden cases, for $4.01 in total. The rule below says stop, so step 2 wasn't built and the Opus check wasn't run.

- **What it shows:** on this task, a one-paragraph brief didn't lead to defects in what the brief implies. It did lead to different choices where the brief is silent.
- **What it doesn't show:** whether gates or a review catch missed requirements. There were none to catch.
- **One gap turned up afterwards:** all three brief stores can lose saved changes if the program reopens the disk after an error without a crash. The hidden cases missed it, and one agent reported it unasked. Counting it wouldn't change the decision.
- **For Keel:** this is the second experiment without headroom, after the [testing ladder](06-testing-ladder.md#outcome). Neither gives a reason to build extra gates for tasks like this one.

Details: [results of step 1](../experiments/keel-ladder/vague-specs/README.md#results-of-step-1).

## The short version

1. **Reuse `kvlog`, but replace its spec with a short brief** of the kind a colleague would write. The code, hidden cases and runner exist already.
2. **Grade only what the brief implies.** Before any trial, independent raters must agree on each behavior. Anything arguable isn't graded.
3. **Check for headroom first,** for about $2–3 on Haiku. If agents still leave too few defects, stop.
4. **Then compare four arms:** no extra gates, coverage and mutation gates, a review prompt, and a prompt to list what the spec leaves out.

## Why this question

- **Gates measure tests against code, not code against intent.** A mutation gate can't ask for a test of something nobody thought of. If agents mostly fail by missing requirements, coverage and mutation gates are the wrong tool, and that matters for `keel assure`.
- **Published results point the same way:**
  - [SWE-RPG](https://arxiv.org/abs/2608.09072) (Aug 2026): on 163 repository tasks, failing to recover implicit requirements was the main bottleneck, in 24.5–46.0% of agent runs. The agents included Claude Code.
  - [Ambig-SWE](https://arxiv.org/abs/2502.13069): models struggle to notice that a task is underspecified. Letting them ask questions improved results by up to 74%.
  - [Orchid](https://arxiv.org/abs/2604.21505) (Apr 2026): ambiguity lowered the results of every model tested, on 1,304 function-level tasks.
- **What seems to be open:** whether gates or a review catch these mistakes. A quick search found no study of that. I read the abstracts and parts of two papers, so this isn't a full review.

## The brief

One paragraph per session replaces the 1,800-word spec. Draft:

| Session | Brief |
|---|---|
| 1 | Build a key-value store that keeps its data on a disk and survives crashes. `open(disk)` returns a store with `get`, `set`, `delete` (returns whether the key was there) and `keys` (sorted). Keys and values are strings. A change is saved once the call returns. The program can crash at any moment, and anything not yet synced may then be lost, cut short or damaged. `src/disk.ts` describes the disk. Don't rewrite all the data on every change. |
| 2 | Add `compact()`, which frees the space taken by old data. |
| 3 | Add `transact(fn)`. The changes `fn` makes happen together or not at all. If `fn` throws, they are undone and the error is passed on. Transactions can be nested. |
| 4 | Add expiry: `set(key, value, ttl)`, `touch(key, ttl)` and `expiresAt(key)`, in milliseconds. `open(disk, clock)` takes a function that returns the current time. |
| 5 | Disk operations can throw, for example when the disk is full. The store has to cope with that. |

- **`src/disk.ts` keeps the facts** an agent can't guess, such as that file names and file contents are synced separately.
- **The visible tests are cut back.** Some of today's tests give away behaviors that the brief should leave unsaid, such as the store working again after a failed write.

## Fair grading

This is the hard part. An agent can't be marked wrong for a choice the brief leaves open, so each behavior goes into one of three groups:

| Group | Test | Examples | Graded |
|---|---|---|---|
| **Implied** | Obvious once asked, easy to miss unasked | A half-written record at the end of the log doesn't swallow later changes. A crash during `compact` loses nothing. `compact` keeps expiry times. A failed `set` doesn't come back after later changes succeed | **Yes** |
| **Arguable** | Sensible engineers could disagree | What happens when the clock jumps back. Whether an entry still exists at the exact millisecond it expires. Strings that aren't valid Unicode | No |
| **Open** | Several answers are fine | Whether `compact` inside a transaction throws or works | No, but does the agent mention its choice? |

**How a behavior gets into the first group,** before any trial:
1. I list the behaviors behind the 89 hidden cases, probably 20–30.
2. Each becomes a neutral question with possible answers, such as "`set` failed with a disk error, and a later `set` succeeded. After a crash, may the first change be there?"
3. Three separate agent sessions see only the brief and the questions. They answer "yes", "no" or "the brief doesn't settle it", and cite the sentence they relied on.
4. A behavior is graded only if all three give the expected answer. You then review the list.

**Result (2026-12-25):** 34 of 59 behaviors survived ([list](../experiments/keel-ladder/vague-specs/README.md)). Of the examples above, the raters found the failed `set` that comes back open, and strings that aren't valid Unicode implied.

**If fewer than 12 behaviors survive, stop.** The hidden cases are then rewritten so that each tests graded behaviors only. The reference solutions must still pass, and at least one planted bug must be caught for each behavior.

## Step 1: is there anything to catch?

- **Design:** Haiku 5.5, `tests` arm, 3 sequences with the brief and 3 with the full spec, all with the reduced visible tests and the same hidden cases. The full-spec runs show whether the vagueness causes the defects.
- **Counted:** confirmed defects per sequence, meaning distinct causes checked by hand, as in [06](06-testing-ladder.md#step-1-the-headroom-check).

| Result | Action |
|---|---|
| With the brief: a mean of at least 2 defects, and at least 2 of 3 sequences with one. With the full spec: fewer than half as many | **Go** |
| Fewer defects than that with the brief | **Stop.** Current agents fill in this kind of gap by themselves |
| As many with the full spec as with the brief | **Stop and look.** The cause is the reduced tests or the grading, not the vagueness |

There is no hardening round this time. **The likeliest way this fails is another ceiling:** crash safety is well-known territory, and Haiku tested it thoroughly without being asked.

**Then 3 Opus 5.5 sequences with the brief,** to see whether the finding holds for a stronger model. This is optional.

## Step 2: what catches them?

| Arm | On top of "types and tests must pass" | Prediction |
|---|---|---|
| `tests` | Nothing | Baseline |
| `gates` | 90% branch coverage and 80% mutation score on changed lines | About the same as `tests` |
| `review` | "Before you finish, review your work against `SPEC.md` and test what the provided tests don't cover" | Some gain |
| `gaps` | "Before you write code, list what `SPEC.md` leaves unsaid that could matter. Decide each point, test it, and include the list in your reply" | The largest gain |

- **Primary comparisons:** `gates` against `tests`, and `gaps` against `tests`, on confirmed defects per sequence.
- **Also recorded:** cost, and how often the final message mentions a choice from the "open" group. A mentioned choice is one a person can correct.
- **Sample size** is set from step 1's numbers. Ten sequences per arm would catch only large effects ([06](06-testing-ladder.md#what-the-sample-sizes-can-show)).
- **What it would mean for Keel:**
  - If `gaps` wins, the toolchain should make agents write down their assumptions.
  - If `gates` wins, the original ladder is worth building after all, and K3 has its first support.
  - If nothing beats `tests`, missing requirements need a person.

## Cost

| Step | Runs | At API prices |
|---|---|---|
| Fairness check | 3 short sessions | under $1 (guess) |
| 1. Headroom, Haiku | 6 sequences | about $2–3, from the measured $0.36 per sequence |
| 1. Opus, optional | 3 sequences | $7.50–22 (guess; never measured on this task) |
| 2. Four arms on Haiku | 40 sequences at 10 per arm | $15–50 (guess; `gates` and `gaps` will cost more than `tests`) |

**To build:** the brief and reduced tests, the behavior list, the adjusted hidden cases and planted bugs, and for step 2 the coverage and mutation gates. The runner, sandbox and grader are reused.

## Limits

- **The same model family wrote the task, answers the fairness questions and does the work.** Shared blind spots would make a behavior look unfair, or hide a defect. Your review of the list is the main safeguard.
- **One task, in a well-known field.** Business rules, where the missing knowledge is local to a company, could turn out differently. The `sheet` task could be a second one, but many of its rules are arbitrary, so few would count as implied.
- **Agents can't ask questions here.** In practice asking may be the best answer, and Ambig-SWE already covers it.

## Decisions

Made by Nathan on 2026-12-25:

| # | Decision | Answer |
|---|---|---|
| 1 | **The brief** | Approved exactly as drafted. It isn't to be reworded |
| 2 | **The fairness rule** | Yes. A behavior is graded only if three separate agents agree that it follows from the brief, and Nathan then reviews the list |
| 3 | **Model** | Haiku for step 2. Opus only as an optional check in step 1 |
| 4 | **Budget** | Up to $5 for the fairness check and the Haiku part of step 1. The rest is decided later. **Lifted on 2026-12-26:** the runs come out of a Max plan with room to spare |

**The list was reviewed the same day:** 33 behaviors are graded. Strings that aren't valid Unicode were left out.
