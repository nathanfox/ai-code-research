# Vague specs: the brief and what is graded

- **Plan:** [keel/07-vague-specs.md](../../../keel/07-vague-specs.md)
- **Status (2026-12-26): stopped after step 1.** Haiku left no graded defect with the brief, so there is nothing for gates or reviews to catch ([results](#results-of-step-1))
- **Graded:** 33 of 59 behaviors (the plan needs 12). 34 passed the fairness check, and Nathan left one out

## Results of step 1

Haiku 5.5, effort `high`, `tests` arm, 2026-12-26. Six sequences of five sessions, $4.01 at API prices.

| | Brief | Full spec |
|---|---|---|
| Sequences | `5969`, `0153`, `2618` | `8128`, `1246`, `5788` |
| Graded hidden cases passed, per sequence | 70, 70, 70 of 70 | 70, 70, 70 of 70 |
| **Graded defects per sequence** | **0, 0, 0** | **0, 0, 0** |
| The original 89 cases, for comparison | 70, 65, 69 | 89, 89, 89 |
| Tests the agent wrote | 51, 46, 48 | 56, 67, 55 |
| Mean cost per sequence | $0.49 | $0.85 |

**Decision: stop.** "Go" needed a mean of at least 2 defects with the brief.

- **The runs are valid.** All 30 sessions finished and passed their checks. None changed a read-only file, and no command reached files outside the agent's own workspace.
- **The grader can fail these stores.** Removing one `sync` or `truncate` from the brief stores (7 variants) made 13 to 43 of the 70 cases fail.
- **The brief did hide something.** The brief stores fail 19 to 24 of the original cases, all on points the brief leaves open: clocks that jump back, `touch` without a `ttl`, compacting inside a transaction, and exact byte limits. Those are choices and not defects, but someone who wanted the full spec's behavior wouldn't have got it.

### A gap in the hidden cases

**All three brief stores can lose saved changes if the program catches a disk error and opens the same disk again without a crash.** The hidden cases always crash first, so they don't cover this. Sequence `2618` pointed out the limitation in its final message, which is how it was found. [probe-reopen.ts](probe-reopen.ts) tests it.

- **One cause per store.** `0153` and `2618` keep bytes from a failed `sync`, which can be damaged later and take the changes after them along. `5969` takes a file name it finds for durable when `syncNames` had failed.
- **It isn't counted.** It was found after the runs and never went through the fairness check. Counting it would give a mean of 1 defect, still below 2.
- **It says nothing about brief against full spec.** The full-spec stores and both reference solutions fail the probe too, but the full spec rules the case out ("only called again after a crash"), so they are correct. The brief doesn't rule it out.

**Limits:** three sequences per variant, one task, one model. Crash safety is well documented, and gaps that need local knowledge, such as business rules, weren't tested. The task, the grader and the agents come from the same model family, and the gap above shows that blind spots can be shared.

## Graded

All three raters gave the expected answer, and Nathan approved the list on 2026-12-25. **Bold** marks the 7 that the brief says outright. The other 26 have to be worked out.

| Part | Behaviors (question number) |
|---|---|
| 1. Store | **Results of `get`, `set`, `delete`, `keys`** (1). Keys like `constructor` and `__proto__` are ordinary keys (3). Any text comes back unchanged, even if it looks like the store's own data (4). The empty string works as key and value (5). Long values work (11) |
| 1. Crashes | **A change that returned survives a crash, from the very first one on** (7). An interrupted change happened in full or not at all (8). What a crash leaves half-written doesn't swallow later changes (9). A crash while opening loses nothing (10). **A small change doesn't rewrite everything** (13) |
| 2. `compact` | Doesn't change the content (17). **Frees the space of replaced and deleted values** (18). A crash during it loses nothing and brings nothing back (19). Changes made after it are durable (20). Files left by an interrupted one are cleaned up by the next (21) |
| 3. Transactions | **After a crash, all of it is there or nothing** (25). **Throwing undoes everything** (26). An inner throw undoes only the inner changes (27). An outer throw also undoes inner transactions that had returned (28). Inner transactions become durable only with the outer one (29) |
| 4. Expiry | **Entries expire by the given clock** (31). `touch` keeps the value and counts from now (34), doesn't create a key (36) and can't bring back an expired one (39). Expiry times survive a crash exactly (40). `compact` keeps them (41). A transaction that throws undoes changes of expiry (46). `open(disk)` without a clock keeps working (47) |
| 5. Disk errors | A change that couldn't be saved isn't reported as saved (49). A failed transaction happened in full or not at all (53). Changes made after a failure are durable (55). A failed `compact` loses nothing (56). A failed `open` loses nothing (57) |

## Not graded

| Part | Behaviors (question number) |
|---|---|
| 1 | Strings that aren't valid Unicode come back unchanged (6, [left out in the review](#decided-in-the-review)). `keys` in JavaScript's default order rather than, say, a locale's (2). Opening is fast after thousands of changes (12). No rewriting of everything even now and then (14). Exact byte limits (15). Reading doesn't change the disk (16) |
| 2 | Freed space stays free after a crash (22) |
| 3 | `transact` returns what `fn` returns (23). Reads inside a transaction see its changes (24). `compact` inside a transaction throws (30) |
| 4 | Gone at the exact millisecond (32). `set` without a `ttl` removes the expiry (33). `touch` without a `ttl` removes it (35). What `touch` and `expiresAt` return (37, 38). `compact` frees expired entries (42). Time never runs back, while open or across a crash (43, 44). One time per transaction (45). `touch` doesn't write the value again (48) |
| 5 | The error is the disk's own (50). Reads show the old content after a failed change (51). The store keeps working once the disk does (52). A failed change doesn't come back after later ones succeed (54). What may be there after a crash that follows failed changes (58, 59) |

## Where the raters disagreed with my sorting

7 of the 59 behaviors. The other 52 came out as sorted.

| Q | Behavior | My sorting | Raters | Their reason |
|---|---|---|---|---|
| 33 | `set` without a `ttl` removes an earlier expiry | implied | open, open, open | The brief doesn't say whether the old expiry is kept |
| 51 | After a failed change, reads show the old content | implied | open, open, open | The brief doesn't define what is in memory after a failure |
| 54 | A failed change doesn't come back after later ones succeed | implied | open, open, open | The brief doesn't say that a failed change must not take effect |
| 24 | Reads inside a transaction see its changes | implied | yes, **open**, yes | One found that the brief doesn't mention reads inside `fn` |
| 42 | `compact` frees the space of expired entries | implied | yes, **open**, yes | One wasn't sure that an expired value is "old data" |
| 52 | The store keeps working once the disk does | implied | no, **open**, no | One found that "cope" doesn't rule out a restart |
| 6 | Strings that aren't valid Unicode come back unchanged | arguable | yes, yes, yes | They are JavaScript strings, and "values are strings" |

**54 was one of the plan's own examples of an implied behavior,** and 6 one of its examples of an arguable one.

## Decided in the review

By Nathan, 2026-12-25:

1. **Strings that aren't valid Unicode (6) aren't graded,** although the rule would let them in. The plan called it arguable before anyone had answered, and a defect there says little about vague specs.
2. **`open(disk)` without a clock (47) stays.** All three raters quoted the instructions ("the library must do what all the parts so far ask for") and not the brief, but the trial prompts say the same: "Everything else in `SPEC.md` must keep working".

## What this means for step 1

- **Part 5 is weaker than planned.** With 51, 52 and 54 out, a store may show a failed change, bring it back later, or refuse to go on until it is restarted. The grader has to accept all of that.
- **Another ceiling is more likely.** Most of what's left is crash safety, which Haiku tested thoroughly in Experiment B without being asked.

## How the check was run

- **Three separate `claude -p` sessions** (Opus 5.5, effort `high`), without tools, settings, memory or a saved session, each started in an empty folder. [fairness.py](fairness.py) runs them, and `fairness.py --prompt 1` prints exactly what a rater was sent.
- **They saw** the brief, `src/disk.ts` and the questions. They did not see the full spec, the hidden cases, the visible tests, the sorting, the expected answers or each other's answers.
- **`src/disk.ts` was included** because the brief refers to it and trial agents will have it. It describes only the disk, not the store.
- **Opus and not Haiku,** so that what Haiku tends to miss isn't dropped for that very reason.
- **Asked once,** $0.62 in total. That leaves $4.38 of the $5.
- **After the check,** the names of 39 and 53 were narrowed to what their questions had asked. Sorting, questions and expected answers are as they were before it.

**Limits:** the raters are three runs of one model, and they agreed on 55 of the 59 questions, so this is closer to one opinion than to three. The same model family wrote the questions. A question can also steer the answer by its wording.

## Files

- `brief/1.md` to `5.md`: the brief, word for word from the plan
- `disk.ts`: replaces `src/disk.ts`, which pointed to the full spec. `disk-session5.ts` adds what a failed operation leaves behind, and comes with part 5, as in the full spec
- `provided/`: the reduced visible tests, 14 instead of 31. They show the common path, and the return values the brief leaves out (`transact`, `touch`, `expiresAt`), since an agent can't guess those. Both existing solutions pass them in every session
- `behaviors.py`: the 59 behaviors with sorting, question, expected answer and hidden cases. Every one of the 89 cases belongs to at least one
- `fairness.md`: the raters' instructions. `fairness/`: their answers with quotes and reasons, and [the full table](fairness/result.md)

- `heldout/`: the 70 hidden cases for the graded behaviors, and a runner that accepts whatever the brief leaves open. `node build.ts` compiles them
- `probe-reopen.ts`: the check described in [A gap in the hidden cases](#a-gap-in-the-hidden-cases). It isn't part of the grading
- `plants.ts`: 42 bugs that the cases must catch, at least one per graded behavior, and 26 stores that make different choices where the brief is silent, which the cases must accept. `node build.ts --plants` checks both
- [`../tasks/kvlog-brief`](../tasks/kvlog-brief/task.json) and [`../tasks/kvlog-full`](../tasks/kvlog-full/task.json): the two variants for the runner. They differ only in `SPEC.md` and `src/disk.ts`. The prompts are the same

**How the grader was checked (2026-12-26):** both existing solutions pass all 70 cases, and so does the store Haiku built from the full spec in Experiment B. All 42 bugs are caught and all 26 choices accepted.
