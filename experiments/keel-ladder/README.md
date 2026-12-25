# Testing ladder (Experiment B, claim K3)

- **Question:** do gates beyond "tests pass" (coverage, mutation, properties, end-to-end) make agent code more correct, and do they pay for themselves?
- **Plan:** [keel/06-testing-ladder.md](../../keel/06-testing-ladder.md)
- **Status (2026-12-25):** the first task, `sheet`, is built and checked. Still to build: the `vcs` task, the five-session runner and the checks. No trials have run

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
- **Expected outputs were read by hand** against each case's stated purpose.
- **The hidden cases are thorough.** They kill 97% of Stryker's 1,227 mutants of the reference. The visible tests kill 71%.
- **The spec was tightened** where the second author had to guess, for example whether moving a cell onto itself counts as a change, and which error `UNDO` gives inside a transaction.

### Known limits

- **Same model family.** Claude wrote the spec and both solutions, so they can share a misreading. Every hidden failure in the first trials gets read by hand.
- **31% of the cases combine sessions** (66 of 215), a little under the plan's one third.
- **Large sheets can be slow.** Fully recomputing whole-sheet sums hundreds of times took the second solution up to 26 seconds. No hidden case does that; the longest checks thousands of simple commands.
