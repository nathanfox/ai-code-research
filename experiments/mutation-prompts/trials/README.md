# Trial setup for the mutation-prompt experiment

- **What:** the workspaces, prompts, runner and grader for steps 1 and 2 of [the plan](../../../keel/10-mutation-prompts.md)
- **Status (2026-12-31):** stopped. A pilot, nine attempts with the first setup and three with the fixed one have run ([outcome](../../../keel/10-mutation-prompts.md#outcome-with-the-fixed-setup)). No more are planned
- **Keep away from trial agents:** like everything in this folder

## Running it

```bash
trials/setup.sh                                                                        # once, and after the VM restarts: 6 minutes, uses the network
trials/run_batch.py --plan step1 --arms general --repeats 3 --max-cost 5 --first-only --approved    # one attempt, to see what it costs
trials/run_batch.py --plan step1 --arms general --repeats 3 --max-cost 5 --approved                 # the other eight
trials/grade.py --rounds results/runs/<id> ...                                         # under a minute per state on this Mac
trials/report.py step1                                                                 # applies the plan's rules
trials/spend.py results/runs/<id> ...                                                  # where the money went
```

One line per attempt goes to `results/trials.jsonl`, or to `results/interrupted.jsonl` if an API or harness error left no result. `results/runs/<id>/` holds the transcript, prompts, changed files after each round, and the grade. It isn't committed.

## How an attempt works

1. **Workspace:** [step 0's](../README.md) library with three bugs in it and the tests for all 11 bugs removed, as one commit without history. The packages are read-only.
2. **Function list:** the same for both arms, in another random order for each repeat. Both are told to cover all functions before going deeper. It has the functions behind the returning bugs, and as many others: those with the hidden bugs, then random ones that have a surviving mutant.
3. **Rounds in one session.** `general` is told to keep going. `mutants` gets up to 10 surviving mutants per round, one from each function in turn, in the order of the function list. At about 77,000 tokens, Claude Code replaces the conversation with a summary. `TASK.md` in the workspace holds the current task in case the summary drops part of it.
4. **Between rounds, `mutants` only:** the mutants just shown are run against the new tests. Those still alive are shown once more, unless the agent has listed them as making no difference. If none are left, it gets the `general` prompt.
5. **The end:** at $0.50, wherever the agent is. The runner adds up the cost after every answer and ends the attempt itself. Claude Code's own budget option isn't used, because it shows the agent what is left. Other limits are 120 minutes awake, 30 rounds, and three rounds in a row without a change.

`trials/prompts.py immer mutants` prints the prompts.

## Grading

The agent's test files are put on an untouched copy of the workspace, then run against 11 changed versions.

| Result | Meaning |
|---|---|
| **Caught** (returning bug) | A test passes now and fails once the fix is undone |
| **Found** (hidden bug) | A test in `bugs/` fails now and passes with the fix |
| **Locked in** (hidden bug) | An ordinary test passes now and fails with the fix |

- **Tests that fail today don't count,** and neither do changes outside the test folder.
- **If a test file doesn't run at all,** its version from the last round in which it ran is used, because the budget can end mid-edit.
- **Files that seem to read the source code** are listed under `look_at`. That, and every found or locked-in bug, has to be checked by hand.
- **`--mutants`** also runs all surviving mutants in the listed functions. It takes much longer and isn't needed for the result.

## How it was checked

`known.py` tests the grader with tests whose result is known. `check.py` runs the real `claude` program against a [fake API](fakeapi.py) on this Mac. No model is involved, and it costs nothing.

| Check (2026-12-29) | Result |
|---|---|
| **Upstream's own tests** | Catch 8 of 8 returning bugs in all three libraries, and find 3 of 3 hidden bugs when put in `bugs/` |
| **No tests** | Nothing caught, found or locked in |
| **Tests that expect a hidden bug's wrong behavior** | Counted as locked in: all 3 for cron-parser and immer, one written by hand for marked |
| **Isolation:** 16 checks, such as network, home folder, this repository, the answers, switching the sandbox off | All hold |
| **Summaries** of long conversations | Start before 100,000 tokens, rounds go on, and their estimated cost is right to $0.001 each |
| **Limits:** cost over several rounds, time, no changes, API error | As expected. The runner's cost equals Claude Code's, and the agent sees neither the limit nor what is left |
| **A scripted attempt per arm and library,** with a file broken in round 2 | Graded correctly in all six |
| **The rules,** on simulated results | With no real difference, `mutants` wins 2% of the time |

**What the checks caught:** in marked, a test file that crashed was reported as having no tests, so an attempt with a broken file would have looked like one that caught nothing.

## Traps

- **The Mac sleeps.** The scripts prevent idle sleep while they run, but not closing the lid.
- **One attempt at a time.** The runner refuses to start if another one is running or was killed. After a hard kill, remove the container (`docker --context colima-dst rm -f trial`) and `/Users/Shared/workspaces/current`.
- **Step 0's data must not be in the system's temp folder.** The runner checks this session's folder names. The answers are in `~/.cache/trial-tools/mutation-prompts`, which agents can't read.
- **One copy of the project per test run.** Some of marked's tests write into the project folder.

## Limits

- **An attempt takes 45 to 71 minutes,** one at a time. If attempts end by time and not by cost, the comparison isn't at equal cost.
- **The cost of summaries is estimated** until the end of a round, because Claude Code doesn't report it as it happens.
- **Setup needs step 0's data** from `~/.cache`. Without it, step 0 has to run again.
- **A test run uses up to 4 of the Mac's 10 cores,** and hours of it heat up the laptop. `TRIAL_CPUS=1` limits it to one. Grading is then much slower.
