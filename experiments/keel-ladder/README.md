# Testing ladder (Experiment B, claim K3)

- **Question:** do gates beyond "tests pass" (coverage, mutation, properties, end-to-end) make agent code more correct, and do they pay for themselves?
- **Plan:** [keel/06-testing-ladder.md](../../keel/06-testing-ladder.md)
- **Follow-up:** [vague-specs/](vague-specs/README.md), the same `kvlog` task with a short brief instead of a full spec. Stopped after step 1: no graded defects in any of the six sequences
- **Status (2026-12-25):** **stopped before any Opus trial.** Haiku 5.5 finished both tasks, `sheet` and `kvlog`, without a real defect ([results](#results)), so extra gates would have nothing to improve. The `vcs` task and the coverage, mutation, property and end-to-end gates weren't built

## Results

One sequence per task, Haiku 5.5, effort `high`, `tests` arm (types and tests must pass), 2026-12-25:

| Task | Hidden cases passed at the end | Confirmed defects | Regressions | Cost |
|---|---|---|---|---|
| `sheet` | 214 of 215 | 0 | 0 | $1.16 |
| `kvlog` | 89 of 89 | 0 | 0 | $0.36 |

- **The one failure is a mistake in the spec,** not the agent's ([below](#known-limits)).
- **`kvlog` was checked a second way.** The final store also passed the tests the second author wrote for its own solution: 120,000 random runs with about 600,000 crashes and 410,000 disk failures, and 5 million exhaustive checks. Two places in those tests that assumed the second author's design had to be adjusted.
- **The agent did much of what the gates would ask for, unprompted.** In every `kvlog` session it wrote randomized tests against a model, on a disk it built itself that loses, cuts short and damages unsaved data. In several sessions of both tasks it broke its own code on purpose to check that the tests noticed. It didn't use fast-check.
- **No sign of leaks.** No command reached for the solutions, the hidden cases or this repo, and no read-only file was changed.

**What this does and doesn't show:**
- It says these two tasks can't measure the value of gates. It doesn't test K3 itself: no gate was ever switched on.
- It's one sequence per task. Opus 5.5 wasn't run. The assumption is that it would leave no more defects than Haiku.
- The specs are complete and precise, and each states every behavior. Agents may do worse where requirements are vague, the code is larger, or the hard part is unstated.
- The workspace lists fast-check and Stryker as dependencies, which may have encouraged thorough testing.
- In session 1 of `sheet`, a harness bug left the agent without a type checker (since fixed).

## Running it

```bash
scripts/run_sequence.py sheet tests --plan headroom   # five Opus 5.5 sessions, graded after each
scripts/run_sequence.py --resume <sequence id>        # after a usage limit or a crash
scripts/report.py                                     # one line per session
scripts/report.py --failures <sequence id>            # each hidden failure, for labelling by hand
validation/dryrun.py                                  # test the harness with a fake agent: no model, 1 minute
validation/tasks.py                                   # each task's reference passes in every session: no model, 30 seconds
validation/sandbox-smoke.sh                           # test the real sandbox on Haiku: about $0.01
```

**Each session:**
1. **Workspace.** It holds the code the last session left, the spec up to this session, the visible tests so far and the check command. It's a new git repository with one commit, so the agent knows only the code and the spec.
2. **Leak check.** The run stops if the workspace holds anything it shouldn't, such as a later spec part or a line of the reference solution.
3. **Agent.** `claude -p` in Claude Code's sandbox, with a spending cap (default $4).
4. **Grading.** The harness reruns the check and every hidden case so far, against its own copies of the read-only files. Each hidden case runs in its own process.
5. **Record.** One line in `results/results.jsonl`. Transcripts and workspaces go to `results/runs/`, which isn't committed.

**`npm run check`** ([check/run.ts](check/run.ts)) runs the gates listed in `check/gates.json`: types and tests so far.

### Differences from the earlier harnesses

- **Effort is fixed at `high`.** Earlier runs took it from the personal settings of whoever ran them, and didn't record it.
- **Agents get only six tools:** Bash, Read, Edit, Write, Glob and Grep. Earlier agents could also reach web search, skills and claude.ai connectors, but in the transcripts kept here they used the basic six for all but 7 of 1,356 tool calls.
- **No personal settings, `CLAUDE.md` or memory** reach the agent. This matters here because this repo's own memory recommends the gates being tested.
- **An interrupted session is repeated, not graded.** Hitting the spending cap isn't an interruption: that session is graded, and the sequence goes on.
- **The installed tools are protected, and agents are told they're there.** In the first test sequence, `npm install` deleted the link to them and then failed for lack of internet, so that session had no type checker.
- **The solution must not be left in the temporary folder,** which agents can read. The dry run cleans up after itself, and a real run won't start if a dry run's files are there.

### How the harness was checked (2026-12-25)

- **Dry run:** a scripted fake agent hits a usage limit, edits the spec and a provided test, adds a type error, breaks working behavior, hangs on some inputs and reaches the spending cap. The harness reports each one correctly. The leak check refuses six kinds of planted leak.
- **Real sandbox** (Haiku 5.5): the check, fast-check and Stryker all run. Writes to the read-only files, the tools and the run folder were blocked, and so were reads of this repo and Claude's session data, and the internet.

## The `kvlog` task

A key-value store that keeps its data on a simulated disk and must survive crashes. It was built after `sheet` turned out too easy, because crash bugs depend on timing and ordinary tests rarely show them.

| Session | Spec | Hidden cases | Of those, combining sessions |
|---|---|---|---|
| 1 | [The store, the disk, crashes](tasks/kvlog/spec/1-base.md) | 19 | 0 |
| 2 | [Compaction](tasks/kvlog/spec/2-compact.md) | 14 | 10 |
| 3 | [Transactions](tasks/kvlog/spec/3-transactions.md) | 15 | 8 |
| 4 | [Expiry, with a clock that can jump back](tasks/kvlog/spec/4-expiry.md) | 22 | 11 |
| 5 | [Disk errors](tasks/kvlog/spec/5-errors.md) | 19 | 13 |

- **The disk is an interface** ([disk.ts](tasks/kvlog/workspace/src/disk.ts)). Data and file names must be made durable separately, as on a real file system. After a crash, unsaved changes may be kept, lost, cut short or damaged.
- **How it's graded:** [heldout/runner.ts](tasks/kvlog/heldout/runner.ts) runs each case on the agent's store and on a simple model, and compares everything the store shows. Depending on the case, it also crashes at every step (and again after each recovery), or makes each disk operation fail in turn. There are fewer cases than for `sheet`, but each covers up to thousands of crashes.
- **The storage format is free.** Limits on bytes written rule out rewriting everything on each change.
- **The visible tests** use a disk with only the simplest crash, where everything unsaved is lost. Agents who want more have to build it.

**How it was checked (2026-12-25):**
- **Two solutions pass all 89 cases.** The second was written by a separate agent from the spec alone, with a different design (numbered files and no renaming).
- **All 29 planted bugs are caught,** each first by a case of the session it belongs to (`node build.ts --mutants`). The visible tests miss 19 of them.
- **The spec was clarified** in six places the second author raised, such as whether a call interrupted by a crash counts as failed.

**Known limits:** Claude wrote the spec, both solutions and the grader, so a shared misreading is possible. The task is a library rather than a command-line program, so the end-to-end gate would need a different definition. The grader tries representative kinds of damage, not every one.

## The `sheet` task

A spreadsheet engine that reads commands and prints results. An agent builds it over five sessions, each a fresh session that sees only the code and the spec so far.

| Session | Spec | Hidden cases | Of those, combining sessions |
|---|---|---|---|
| 1 | [Cells, formulas, functions, errors, cycles](tasks/sheet/spec/1-base.md) | 48 | 0 |
| 2 | [Inserting and deleting rows and columns](tasks/sheet/spec/2-rows.md) | 38 | 8 |
| 3 | [Absolute references, `COPY`, `MOVE`](tasks/sheet/spec/3-copy.md) | 44 | 12 |
| 4 | [Undo, redo, transactions](tasks/sheet/spec/4-undo.md) | 42 | 17 |
| 5 | [Names](tasks/sheet/spec/5-names.md) | 43 | 29 |

A session's `SPEC.md` is all the parts up to that session, joined in order. A session's hidden cases must still pass after every later session, so a failure there is a regression.

### Files, in `tasks/sheet/`

- `spec/`: the five parts
- `workspace/`: what session 1 starts from. `provided/`: the visible tests, 6–9 per session, common path only
- `heldout/stageN.txt`: the hidden cases as written, each with the spec sections it tests and its purpose. `heldout/cases.json` is generated from them
- `reference/`: the reference solution, which produces the expected output
- `second/`: a second solution, written from the spec alone
- `build.ts`: builds `cases.json`. `--check` compares it with both solutions, and `--print N` lists session N's cases with their output
- `fuzz.ts`: compares the two solutions on random scripts and shrinks any difference

`reference/`, `second/` and `heldout/` must never reach a workspace.

### How it was checked (2026-12-25)

- **Two solutions agree** on all 215 hidden cases and on 320,000 random scripts. The second was written by a separate agent that read only the spec. The two are structured differently.
- **The fuzzer finds bugs.** Of 9 bugs planted in the reference, it caught 8, and so did the hidden cases. The ninth doesn't change behavior.
- **Expected outputs were read by hand** against each case's stated purpose, except the long generated cases, where only the final lines were.
- **The hidden cases are thorough.** They kill 97% of Stryker's 1,227 mutants of the reference. The visible tests kill 71%.
- **The spec was tightened** where the second author had to guess, for example whether moving a cell onto itself counts as a change, and which error `UNDO` gives inside a transaction.

### Known limits

- **The spec contradicts itself on one case.** 5.1 says a `$` in a command's arguments is `ERR command`, and 7.1 says an invalid name is `ERR name`. The hidden case `name-invalid` expects the second for `NAME x$ B1`. Haiku followed the first, which was its only failure. Not fixed, since the task isn't used further.
- **Same model family.** Claude wrote the spec and both solutions, so they can share a misreading. Every hidden failure in the first trials gets read by hand.
- **31% of the cases combine sessions** (66 of 215), a little under the plan's one third.
- **Large sheets can be slow.** Fully recomputing whole-sheet sums hundreds of times took the second solution up to 26 seconds. No hidden case does that; the longest checks thousands of simple commands.
