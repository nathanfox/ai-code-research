# Testing ladder (Experiment B, claim K3)

- **Question:** do gates beyond "tests pass" (coverage, mutation, properties, end-to-end) make agent code more correct, and do they pay for themselves?
- **Plan:** [keel/06-testing-ladder.md](../../keel/06-testing-ladder.md)
- **Status (2026-12-25):** the first task, `sheet`, and the five-session runner are built and checked. Still to build: the `vcs` task, and the coverage, mutation, property and end-to-end gates. A test sequence on Haiku is under way; no Opus trials have run

## Running it

```bash
scripts/run_sequence.py sheet tests --plan headroom   # five Opus 5.5 sessions, graded after each
scripts/run_sequence.py --resume <sequence id>        # after a usage limit or a crash
scripts/report.py                                     # one line per session
scripts/report.py --failures <sequence id>            # each hidden failure, for labelling by hand
validation/dryrun.py                                  # test the harness with a fake agent: no model, 1 minute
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

- **Same model family.** Claude wrote the spec and both solutions, so they can share a misreading. Every hidden failure in the first trials gets read by hand.
- **31% of the cases combine sessions** (66 of 215), a little under the plan's one third.
- **Large sheets can be slow.** Fully recomputing whole-sheet sums hundreds of times took the second solution up to 26 seconds. No hidden case does that; the longest checks thousands of simple commands.
