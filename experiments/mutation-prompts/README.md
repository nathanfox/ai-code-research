# mutation-prompts

- **What:** step 0 of [the plan for Experiment F](../../keel/10-mutation-prompts.md): are there enough past bugs to grade with, and can surviving mutants lead to them?
- **Status (2026-12-31):** step 0 passed both checks. Step 1 ran twice with the [trial setup](trials/README.md), the second time only partly. The experiment is stopped ([why](../../keel/10-mutation-prompts.md#outcome-with-the-fixed-setup)). [What it means for the plan](../../keel/10-mutation-prompts.md#outcome-of-step-0)
- **Keep away from trial agents:** the files here name every returning and hidden bug

## Results

| | cron-parser | immer | marked | Total |
|---|---|---|---|---|
| Candidate fixes | 28 | 16 | 11 | 55 |
| Usable | 24 | 14 | 11 | 49 |
| Chosen: returning + hidden | 8 + 3 | 8 + 3 | 8 + 3 | 24 + 9 |
| Mutants | 1,940 | 2,276 | 7,466 | 11,682 |
| Surviving, by Stryker (with "not covered") | 237 | 468 | 1,790 | 2,495 |
| **Returning bugs that a survivor leads to** | **7 of 8** | **5 of 8** | **6 of 8** | **18 of 24** |
| Such survivors per bug | 0–8 | 0–7 | 0–30 | |

"Leads to" means that the bug's upstream tests kill the mutant, while the tests left in the workspace don't.

**Why six candidates dropped out:** four are caught by more than five tests, undoing one breaks the code, and undoing one causes an endless loop.

**For all 33 chosen bugs,** the remaining tests don't notice the bug, and the upstream tests tell the two versions apart.

## Can Stryker's verdicts be trusted?

Mostly yes. I ran mutants again with a separate driver and the libraries' own test commands.

| | Survivors run again | Killed mutants run again |
|---|---|---|
| cron-parser | All 237 alive | 80 of 80 dead |
| immer | 467 of 468 alive | 80 of 80 dead, but with the 90-second limit described below, so this is weaker evidence |
| marked | All 79 linked ones and 58 of 60 others alive. **The other 1,651 weren't checked** | 75 of 76 dead, one alive. The last 4 of the sample didn't run |

**My driver was wrong twice, Stryker wasn't.** Both mistakes made living mutants look dead:
- **Time limit:** 90 seconds was too short on a busy machine. In immer, 48 of 49 disagreements disappeared with 300 seconds.
- **Copies in one folder:** marked's man page tests rewrite one file in the project folder, so suites running side by side broke each other. This threw out 45 of 79 linked mutants at first ([first try](results/marked/links-first-try.log)). These tests are now ignored, along with marked's timing tests.

**The trial setup must avoid the second mistake:** one copy of the project per test run.

## Odds of being shown a useful mutant

[Full table for the first design](results/odds.txt), from `odds.py`. Expected number of the 24 returning bugs for which an agent sees at least one mutant that leads to them:

| Mutants shown per attempt | Random, whole library (first design) | From the listed functions (final design) |
|---|---|---|
| 10 | 1.9 | 4.9 |
| 30 | 5.2 | 11.6 |
| 50 | 7.5 | 14.9 |
| 100 | 11.4 | 16.0 |

- **The last column** comes from `trials/scope.py`: the functions behind the returning bugs, as many decoys, and one mutant from each function in turn.
- **The full table** also has a rougher version of it, with "within 10 lines of a fix" in place of functions.
- **Showing one mutant per line first** changes almost nothing.
- **All of it assumes** that no mutant is shown twice and that tests written for one mutant don't kill others.

## Files

| File | Purpose |
|---|---|
| `azure/`, `box`, `setup.sh` | The VM, the container without network, and the libraries at fixed commits |
| `find-fixes.py`, `candidates.json` | Search for past fixes in the Git history |
| `qualify.py`, `compose.py`, `remove-tests.cjs` | Check each bug, choose with a fixed seed, build the workspaces |
| `stryker.sh`, `marked-tests.mjs` | The mutation runs |
| `mutants.py`, `links.py` | Which survivors lead to which bug. `links.py` skips the full recheck, for marked |
| `disagree.py`, `reasons.py` | Why my driver and Stryker disagree |
| `odds.py` | The table above. Needs the raw reports, which contain the libraries' code and aren't stored here |
| [`trials/`](trials/README.md) | The setup for the trials |
| `results/` | Logs, chosen bugs, and survivors by file and line |

## Running it again

This costs money and runs third-party code, so ask first. The VM ran for 6.6 hours, about $5 at list price. Roughly two of those hours went into my two mistakes.

1. `azure/vm.sh up` and `put`, then `azure/vm-docker.sh` on the VM
2. `./box net bash setup.sh`
3. For each library: `qualify.py`, `compose.py`, `stryker.sh prep` and `run`, `compose.py <library> link`, then `mutants.py`, or `links.py` for marked
4. Fetch `work/`, then `azure/vm.sh down`

Mutation runs took 4.5 minutes for cron-parser, 15 for immer and 82 for marked, on 16 cores.
