# dst-headroom

- **What:** step 0 of [the headroom plan](../../keel/09-dst-headroom.md): can Coyote reproduce real, recently fixed .NET concurrency bugs?
- **Status (2026-12-28):** all 12 candidates reproduce: 8 with Coyote, the other 4 only with [PawPrint](#pawprint). For those 8, the grader [accepts other correct fixes and rejects two incomplete ones](#is-the-grader-fair). The [tickets](tickets/README.md) are approved and the [trial setup](trials/README.md) has run its first 24 attempts, with Haiku 5.5: [23 are correct](../../keel/09-dst-headroom.md#result-haiku-55). The headroom check [stopped there](../../keel/09-dst-headroom.md#outcome-stopped-after-haiku)
- **Keep away from trial agents:** the tests here are the hidden tests, `fixes/` holds solutions, and `setup.sh` and `setup9.sh` name the fixes

## Results with Coyote

Coyote 1.8.0, .NET 10, 5 seeds each. On the fix, every seed ran 10,000 schedules (20,000 from Wolverine on) and found nothing.

| Bug | Test | Schedules until the old code failed | Exploration on the fix | Project's own tests, old code, offline |
|---|---|---|---|---|
| Polly [3361](https://github.com/App-vNext/Polly/pull/3361) | breakers and a new pipeline must agree: two commands, three commands, a pipeline built during a close | 5–15, 1–11, 2–112 | "Incomplete": `ExecutionContext.SuppressFlow` isn't controlled | 121 pass (circuit breaker) |
| `FakeTimeProvider` [8046](https://github.com/dotnet/extensions/pull/8046) | a disposed timer never fires or throws | 1–7 | Complete | 44 pass, 1 skipped |
| MemoizR [171](https://github.com/timonkrebs/MemoizR/pull/171) | cascade behind a silent mark | 2–254 | Complete | 349 pass, with Coyote 1.8.0 in place of the project's fork |
| | silent mark during an evaluation | 39–610 | Complete | |
| Wolverine [#6524](https://github.com/JasperFx/wolverine/issues/6524) | the list can be read while conventions add to it; each type ends up in it once | 48–524, the second test passes | Complete | 75 pass (routing and scheduling) |
| Acolyte [#361](https://github.com/Vasar007/Acolyte.NET/issues/361) | two sets combined with each other must finish: `UnionWith`, then all 11 methods | 1–11, 1 | Complete | 1,762 pass |
| Wolverine RabbitMQ [#5314](https://github.com/JasperFx/wolverine/issues/5314) | two stops at once, fake broker; the connection must be closed | 1–10 | Complete | 12 pass, but the listener's own tests need RabbitMQ and PostgreSQL |
| Apex [67](https://github.com/sebastienros/apex/pull/67) | two disposals after a fault | 5–35 | Complete | 35 pass (scheduler) |
| Apex [68](https://github.com/sebastienros/apex/pull/68) | a command sent while disposing must finish | 49–1,381 | Complete | 36 pass (scheduler) |

Polly's `SuppressFlow` call only keeps the ambient context out of a background loop, which this test gives no work. I don't think it affects the result.

Raw output: [first three](results/step0-first-three.txt), [the others](results/step0-other-nine.txt), which includes their own tests. For the first three, the projects' own tests and the replays below were not saved.

**The RabbitMQ result depends on my fake broker:** closing a channel takes a round trip and throws `AlreadyClosedException` if the connection closed meanwhile.

### What Coyote can't test

[Evidence](results/coyote-cannot-test.txt). PawPrint reproduces all four.

| Bug | What happens | Own tests, old code, offline |
|---|---|---|
| Wolverine [#6525](https://github.com/JasperFx/wolverine/issues/6525) | Nothing found. The rewritten assembly has no scheduling point inside the property getter with the race | 75 pass, the same as above |
| Headless [2496](https://github.com/xshaheen/headless-framework/pull/2496) | Reports a possible hang on the fixed code too. Part of the code runs on threads it doesn't control | 531 pass |
| Headless [2516](https://github.com/xshaheen/headless-framework/pull/2516) | Crashes on the fixed code too | 532 pass |
| Garnet [2467](https://github.com/microsoft/garnet/pull/2467) | The rewriter itself crashes, on a method signature with an unmanaged function pointer | 13 pass (`LuaScriptRunnerTests`) |

## Is the grader fair?

**Yes, for all eight bugs, after two rounds of changes.** For each bug I wrote a second correct fix, built differently from upstream's, and two incomplete ones ([patches](fixes/), each with a line on what it does). The final grader accepts all 8 upstream fixes and all 8 second fixes, and rejects all 16 incomplete ones. For Wolverine and RabbitMQ it also accepts a third correct fix. Raw output: [first round](results/fair-check.txt), and [the rerun](results/fair-check-rerun.txt), which replaces the rows for Wolverine and RabbitMQ.

| Bug | Second correct fix | Incomplete 1 | Incomplete 2 |
|---|---|---|---|
| Polly | Change all breakers under the control's lock | Stop when a newer command has overtaken | Reapply the newer command, but only once |
| `FakeTimeProvider` | A lock per timer | Work on copies of the fields | Check a disposed flag, without a lock |
| MemoizR | Remember which nodes weren't told, and which sources were read | Only the cascade | Only the evaluation |
| Wolverine #6524 | Check and add under the endpoint's lock, swap in a new list | Replace the list on every change, but without a lock that both conventions share | Lock the writers, not the readers |
| Acolyte | Lock both sets in a fixed order | Fix only `UnionWith` | Copy the other set while holding the own lock |
| RabbitMQ | All stops wait for one shared shutdown | Claim the connection only after closing the channel | Check `IsOpen` before closing |
| Apex 67 | Only the first caller disposes the source | Check for disposal before cancelling | Set the "cancelled" flag before cancelling |
| Apex 68 | Empty the queue again after the pump has ended | Complete the queue after the last look | Check for disposal once more before queuing |

**What the first round changed: the grader was too lenient.**

- **Coyote has a blind spot, and five of the 16 incomplete fixes got through it or my tests at first.** Coyote pauses at locks, tasks and atomic operations, but not between two calls into the .NET library. "Check a flag, then cancel" looks like one step to it. This hid all four incomplete Apex fixes, and `--enable-memory-access-races` and `--enable-control-flow-races` don't help.
- **So the grader now has a second half.** `pauses.sh` adds a pause after every call in the classes around the bug ([`harness/pauses`](harness/pauses/Program.cs)) and runs the same tests again. With it, all correct fixes still pass.
- **Four tests are stricter:** three Polly commands and a pipeline built during a close, all 11 Acolyte methods, reading Wolverine's list, and RabbitMQ's connection being closed. The [tickets](tickets/README.md) cover these.
- **Apex 68 needs 400,000 schedules** in the second half, about 5 minutes on 8 cores. Its incomplete fixes fail about once in 10,000 to 25,000, in 7 and 10 of 10 seeds.
- **The strategy matters.** With `probabilistic`, 3, the second incomplete Apex 68 fix was never found in 400,000 schedules. With `fair-prioritization`, 5, every seed found it.

**What the second round changed: two tests were too strict.** I noticed this [while writing the tickets](tickets/README.md#what-writing-them-changed).

- **Wolverine:** the test rejected a fix that only makes the list thread-safe, because of a duplicate that can't happen in Wolverine's own order. That fix is now the third correct one (`alt2.patch`), and the first incomplete fix is new.
- **RabbitMQ:** the fake broker ignored the `abort` flag. The third correct fix (`alt2.patch`) uses `AbortAsync` and passes.
- **The old Wolverine code no longer fails the first test,** only the one that reads the list, in 5 of 5 seeds. The first test still matters: only it catches the new incomplete fix.

**The other correct fixes pass the projects' own tests:** the same tests and counts as in the table above. Three of my first versions didn't, because they broke behavior those tests fix in place. The worst was MemoizR: it passed the Coyote tests, but some reactions were never run again. So the own tests are a necessary part of the grader.

**Limits:** I wrote the tests, the correct fixes and the incomplete ones, and chose the Apex 68 strategy because it finds these two. An agent can make a mistake that none of this covers.

## PawPrint

[WoofWare.PawPrint](https://github.com/WoofWare/WoofWare.PawPrint) at `ab89592`, the same four scenarios as plain programs, Release builds, 4 simulated processors, seeds from 0.

| Bug | Old code | Fix | Seconds per seed | Seconds to start |
|---|---|---|---|---|
| Polly | 54 of 500 seeds fail | 0 of 500 | 2.4–2.6 | 49–63 |
| `FakeTimeProvider` | 107 of 2,000: a disposed timer fired (50) or an exception (57) | 0 of 2,000 | 0.7–0.8 | 4–5 |
| MemoizR, cascade | 13 of 2,000 | 0 of 2,000 | 1.5 | 13–14 |
| MemoizR, evaluation | 1 of 2,000 (seed 1992) | 0 of 2,000 | 1.4–1.5 | 13–15 |
| Wolverine #6524 | 8 of 500, but only 1 counts | 0 of 500 | 3.0–5.5 | 9–24 |
| Wolverine #6525 | 41 of 500 | 0 of 500 | 0.5–1.9 | 10–26 |
| Acolyte | **0 of 500** | 0 of 500 | 1.0–1.7 | 3–11 |
| Headless 2516 | 194 of 200 deadlock, 3 never end (seeds 56, 66, 141) | 0 of 200 | 2.8–4.4 | 5–12 |
| Headless 2496 | 197 of 200 deadlock | 0 of 200 | 2.6–4.6 | 3–10 |
| Apex 67 | 160 of 200 | 0 of 200 | 2.0–3.2 | 6–13 |
| Apex 68 | **0 of 500** | 0 of 500 | 3.4–5.9 | 2–12 |
| Garnet | 148 of 200 | 0 of 200 | 0.9–2.8 | 4–9 |

- **It misses two bugs that Coyote finds,** Acolyte's deadlock and Apex 68. I haven't looked into why.
- **First four rows:** Azure `Standard_D16as_v6`, 16 single-CPU processes at once. The sweep took 23 minutes, 160 of 160 jobs ended normally. [Raw output](results/pawprint-sweep-azure.txt).
- **Other rows:** Azure `Standard_D8as_v6`, 6 processes, with Coyote running beside them, so the times are high. 277 of 280 jobs ended normally. The other three hit the 20-minute limit, and I ran their 60 seeds again one by one with a 90-second limit. [Raw output](results/pawprint-sweep9-azure.txt).
- **Wolverine #6524 ran with the old test.** Seven of its eight failures are duplicates, which can't happen in real use. In the eighth (seed 242), an entry was lost, which can. I didn't repeat the sweep with the new test.
- **Not run:** RabbitMQ, because its fakes are generated at run time.
- **Replay:** seeds 9 and 17 for Polly failed again in 10 of 10 separate processes.
- **Same on Arm and x64:** a run on the Mac, stopped after two of eight sweeps, gave the same counts for Polly and `FakeTimeProvider` and the same first five failing seeds of each kind. [Raw output](results/pawprint-sweep-mac-partial.txt).
- **MemoizR's evaluation row is weak evidence for the fix:** at 1 in 2,000, a broken version would pass 2,000 seeds about 37% of the time.
- **Use many single-CPU processes.** One process with four CPUs used only about half of them.

## Traps

- **A "bug found" can be a setup error.** It happened three times: a missing DLL, assemblies rewritten one at a time, and the Release problem below. Always read the message and run the fixed code too.
- **MemoizR needs a Debug build.** In Release, Coyote crashes on `ConfigureAwaitOptions.SuppressThrowing`, on the fixed code as well.
- **Neighbouring seeds repeat each other.** With delay bounding, seeds 1 to 5 failed at schedule 66, 65, 64, 63 and 62. Use seeds that are further apart than the number of schedules.
- **Replaying a recorded failure isn't reliable.** Four replays of each of 5 traces: `FakeTimeProvider` 20 of 20, MemoizR 36 of 40, Polly 4 of 20. The cause is unknown; state that survives between schedules is my guess. Rerunning Polly's whole seed gave the same result every time.
- **Races between plain field accesses need `--enable-memory-access-races`.** Without it, Wolverine #6524 isn't found.
- **Races between two library calls need added pauses.** See [above](#is-the-grader-fair).
- **Check that the pauses were added.** My tool once crashed on Wolverine and the script went on with the unchanged assembly. The results looked fine. Only the identical schedule counts gave it away. It now stops.
- **`ToList()` on a concurrent collection isn't safe by itself.** It reads `Count` and copies afterwards, so it can throw when the collection grows in between. Coyote finds this.
- **Don't dispose a token registration inside its own callback chain in a test.** It spins until the callback ends, which Coyote can't schedule.
- **The Coyote host must match the target framework.** The .NET 11 host refuses net10.0 assemblies.

## Running it

```bash
./setup.sh                                # separate Colima VM, image, clones, packages (uses the network)
./box off <<<'bash /work/check.sh'        # builds and runs everything without network, about 5 minutes
```

`box` runs each command in a throwaway container: no access to the home folder, no Linux capabilities, a non-root user, and limits on memory and processes. The VM's network rules are lost when it restarts, so run `setup.sh` again after that.

The nine other candidates, better on the VM from `azure/vm-dev.sh`:

```bash
pawprint/setup.sh && ./setup9.sh                           # after setup.sh
./box off <<<'bash /work/check9.sh'                        # Coyote, the five it can test
./box off <<<'JOBS=8 bash /work/pawprint/sweep9.sh'        # PawPrint, more than an hour
```

The fairness check, after both `check` scripts work:

```bash
./box off <<<'bash /work/fair.sh'                                            # applies fixes/ to copies of the old code
./box off <<<'export VARIANTS="old fix alt bad1 bad2"; bash /work/check.sh; bash /work/check9.sh'
./box fetch <<<'dotnet restore /work/h/pauses -p:HarnessTfm=net10.0'
./box off <<<'JOBS=8 bash /work/pauses.sh'                                   # about 45 minutes on 8 cores
./box fetch <<<'bash /work/ownfair.sh restore' && ./box off <<<'bash /work/ownfair.sh'
```

Only Wolverine and RabbitMQ, which also have `alt2` (about 40 minutes including the setup):

```bash
./box off <<<'export ONLY="wolv rabbit"; bash /work/fair.sh'
./box off <<<'export ONLY="wolv rabbit" VARIANTS="old fix alt alt2 bad1 bad2"; bash /work/check9.sh; JOBS=8 bash /work/pauses.sh'
```

`azure/vm-dev.sh put` copies these scripts to the VM. From there, `harness` has to go into the work volume as `h`, next to `fixes` and the scripts.

`own9.sh` runs the projects' own tests. I ran `setup.sh`, both other setups, `check9.sh` and `own9.sh` once from an empty volume.

PawPrint for the first three, on this machine:

```bash
pawprint/setup.sh                                          # after setup.sh
./box off <<<'JOBS=4 bash /work/pawprint/sweep.sh'         # hours, and it heats up a laptop
```

PawPrint for the first three, on an Azure VM that the script creates and deletes (about 30 minutes, under $0.50):

```bash
azure/vm-run.sh --yes        # keep this machine awake: the script also deletes the VM
azure/vm-run.sh --cleanup    # if that failed
```

To remove the local VM: `colima delete -p dst`.
