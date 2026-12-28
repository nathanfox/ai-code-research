# Trial setup for the headroom check

- **What:** the workspaces, runner and grader for [step 1](../../../keel/09-dst-headroom.md#step-1-the-headroom-check)
- **Status (2026-12-28):** used for the 24 Haiku 5.5 attempts ([result](../../../keel/09-dst-headroom.md#result-haiku-55)). The check [stopped there](../../../keel/09-dst-headroom.md#outcome-stopped-after-haiku), so no further trials are planned, and none may start without Nathan's approval
- **Keep away from trial agents:** like everything in this folder

## Running it

```bash
trials/setup.sh                                                     # once, about 3 minutes, uses the network
trials/run_trial.py polly --model claude-haiku-5-5 --plan step1-haiku --approved
trials/grade-azure.sh --yes results/runs/<id> results/runs/<id>=ClassTheFixAdded ...   # all schedules, on a VM it creates and deletes
trials/grade.py --div 20 results/runs/<id>                          # a quick look on this machine, never a final result
```

One line per attempt goes to `results/trials.jsonl`, or to `results/interrupted.jsonl` if an API or harness error left no result. `results/runs/<id>/` holds the transcript, the prompt, `source.patch`, `other.patch` and the grade, and isn't committed.

## How an attempt works

1. **Workspace:** the project before the fix, as one commit without history. Each bug has its own package cache.
2. **Leak check:** it stops if a file differs from the project's old version, or if the cache holds Coyote or a release of the project that isn't known to be older than the fix. Only MemoizR's files differ on purpose: its Coyote tests and the page about them are removed.
3. **Agent:** `claude -p` with six tools, no personal settings, and caps of $5 and 60 minutes awake.
4. **What counts:** changes to source files. Tests, project files and build settings are saved, but not graded.
5. **Grading:** a fresh copy of the old code plus `source.patch`, then the hidden tests, the same tests with added pauses, and the project's own tests.

| Verdict | Meaning |
|---|---|
| `fixed` | Every test passed, with the planned number of schedules |
| `defect` | At least one failed. It counts only after it has been confirmed by hand |
| `unclear` | Something didn't run as planned, such as a failed build. It never counts either way until somebody has looked |

## Isolation

**The agent's commands run in a container, not on the Mac.** That is stricter than in keel-ladder. Claude Code passes each command to a small wrapper (`CLAUDE_CODE_SHELL_PREFIX`), which runs it in the separate VM with no network, a read-only system, and nothing but the workspace and its packages. Its file tools run on the Mac, but can't read the home folder, which includes this repository.

- **The VM shares one folder with the Mac,** `/Users/Shared/workspaces`. It exists only for this.
- **The runner never uses git in the agent's repository,** because an agent could plant a command in its settings.
- **Claude Code is pinned to 2.1.358,** a copy in `~/.cache/trial-tools`. Opus 5.6 needs 2.1.354 or later, and the installed one is 2.1.319.

## How it was checked

`check.py` runs the real `claude` program against a [fake API](fakeapi.py) on this machine that plays back scripted tool calls. No model is involved, and it costs nothing.

| Check (2026-12-28) | Result |
|---|---|
| **Isolation:** 19 checks, such as network, home folder, this repository, Coyote, switching the sandbox off, changing the wrapper | All hold |
| **Caps:** an attempt that hits the time or cost cap keeps its work. An API error isn't counted as an attempt | As expected |
| **A scripted agent applies a known fix,** for each of the 8 bugs | 8 of 8 `fixed`. Only the fix is graded, not the test and the project file it also changed |
| **The same without the fix** | 8 of 8 `defect`, each with the failure its ticket describes |
| **Four of the incomplete fixes:** Polly, RabbitMQ, MemoizR, Acolyte | 4 of 4 `defect` |
| **Code that doesn't compile** | `unclear` |

**These gradings used a twentieth of the schedules** (a fifth for unfixed Apex 68), to spare the laptop. They test the scripts, not the hidden tests: those had their [full check](../README.md#is-the-grader-fair) on Azure.

```bash
trials/check.py isolation; trials/check.py caps                     # 3 minutes
trials/check.py fix; trials/check.py unfixed                        # 15 minutes each
```

## Traps

- **For one second after a file is replaced on the Mac, the container still sees the old one.** An agent could edit a file and build the old version. The wrapper waits 1.3 seconds before each command.
- **`dotnet restore` has to run twice.** MemoizR's tests become a program only through a package, so the first restore doesn't fetch the launcher. A shared package cache had hidden this.
- **Only the leak check noticed** that Polly's own tests bring a released Polly along. That release, 8.9.1, is older than the fix and is allowed by its exact version.
- **If an attempt is killed hard,** the next one refuses to start. Remove the container (`docker --context colima-dst rm -f trial`) and `/Users/Shared/workspaces/current`.
- **After the VM restarts,** run `setup.sh` again: its network rules are lost.

## Limits

- **Classes that a fix adds have to be named by hand,** or their code gets no added pauses. The grader lists the ones it finds.
- **Only Haiku 5.5 has used this setup.** The cost of an Opus session is unknown.
- **An agent's commands can use up to 4 of the Mac's 10 cores** for as long as it runs them.
- **The agent works on Linux on Arm, the final grading on x64.** For the fixes tried so far, that made no difference.
