# 09: DST Headroom Check (plan)

- **Question:** do current agents still fail to fix real concurrency bugs? If they do, does a tool that controls scheduling help, and do better traces help more?
- **Status (2026-12-28):** step 0 is done: [all 12 candidates reproduce](../experiments/dst-headroom/README.md), 8 with Coyote and the other 4 only with [PawPrint](#a-second-tool-pawprint). The [tickets](../experiments/dst-headroom/tickets/README.md) are approved, and the [trial setup](../experiments/dst-headroom/trials/README.md) works. **Stopped after Haiku 5.5** ([outcome](#outcome-stopped-after-haiku)): [23 of its 24 attempts are correct](#result-haiku-55), and no bug is hard for it. Opus 5.6 and step 2 weren't run
- **Follows:** [08-dst-direction.md](08-dst-direction.md), which left the state of Spaghetti Bench open
- **Keep away from trial agents:** this file names the bugs and links the fixes

---

## The short version

1. **Use real .NET bugs, not Spaghetti Bench.** Its "with Fray" results come from a tool that returned stale output, few of its bugs are usable, and all merged fixes are older than the models' training cutoff.
2. **Only bugs whose fix became public after October 2026 count.** That is the training cutoff of Opus 5.6. I found 12 candidates and need 8 to qualify.
3. **Qualify the bugs first, without agents:** Coyote must fail on the old code and pass on the fix. Eight of the 12 candidates do, exactly the minimum, and for all eight the grader accepts a second correct fix and rejects two incomplete ones. Coyote can't test the other four, but PawPrint can ([decision 9](#decisions-for-nathan)).
4. **Then the headroom check:** 3 attempts per bug, no tool. Go on only if at least 3 bugs defeat Opus 5.6 in 2 of 3 attempts.
5. **Then three arms:** no tool, Coyote, and Coyote with better traces.

PawPrint is far slower than Coyote and misses two bugs that Coyote finds, but it replays exactly and handles code that Coyote can't. I'd use it to check results, [not as a fourth arm](#a-second-tool-pawprint).

The likeliest way this ends is another ceiling. The plan is built to find that out before the toolkit is started. **That is what happened:** it [stopped after Haiku](#outcome-stopped-after-haiku), so point 4 never reached Opus and point 5 was not run.

## Spaghetti Bench: the open points

Read at commit `62a1cfe`. I also read all 469 published Kafka traces, which are on a public server. None of the benchmark's code was run.

### The Fray tool in the published runs was broken

**`rerun_fray` returned the result of the previous call, and the first call returned nothing.** The tool's code turns empty output with exit code 0 into "✅ Test PASSED - No concurrency bug detected".

| Measured over 452 calls, in 217 of the 244 "with Fray" attempts | |
|---|---|
| Calls that came back in under 2 seconds. The run needs up to 5,000 iterations | 442 |
| First calls that came back empty | 217 of 217 |
| Empty results with exit code 0, shown as "passed" | 233 |
| Quick calls with Fray output and a time in it, where that time is before the call | 93 of 93 |
| Failed attempts whose last rerun was an empty "pass" | 107 |

Most of those 107 agents then reported that Fray had verified the fix (88 by keyword match, a few read by hand).

- **What it means:** the published comparison doesn't show what a working tool does, in either direction.
- **Also missing:** the prompt tells agents to use `replay_fray`, which had been removed. No attempt called it.

### Why attempts have no trace

**A trace is written only if everything succeeds:** the agent finishes, the project builds again, and Fray completes. A timeout (20 minutes), a build error, an API error or a failed setup leaves nothing, and the statistics count it as a failure.

- **191 of 660 attempts are missing.** 66 belong to six repetitions without a single Kafka trace, which suggests a problem with the run and not with the agents. The other 125 are scattered.
- **The cause can't be recovered per attempt.** Timeouts are plausible for GPT-5.2 without Fray (25 of 55 missing, median 12 minutes for the rest), but not for Gemini 3 Pro without Fray (38 missing, median 5 minutes).

### Does grading restore the original test?

**No.** `verify()` rebuilds the agent's workspace and runs the test it finds there. In practice this mattered little: only 3 of the 143 successes had edited a test file.

Two related problems:

- **The workspace is a full clone,** so the fixes are in its Git history. 59 attempts ran Git history or diff commands, and at least two searched all branches.
- **247 of the 469 published patches are empty,** 214 of them among the 225 from the arm without Fray, although the traces show edits. Most fixes can't be graded again from the patches.

### The Kafka bugs have little headroom

| Bug with a confirmed source fix | Opus 4.5 with Fray | Opus 4.5 without |
|---|---|---|
| `getTasksFromRestoredActiveTasks` | 3/5 | 2/4 |
| `notAddThreadWhenError` | 4/5 | 4/4 |
| `throwStreamsExceptionOnStartup` | 2/3 | 2/2 |

- **Three bugs were never fixed by anyone** (0 of 135 traces). One has a test-only fix upstream, and the other two have none. They lower every model's score without showing that it can't fix source code.
- **Opus 4.5 is several versions old,** so expect less headroom now.

### The 10 unpublished bugs

**Two distinct bugs are usable at most.**

| Bugs | Upstream | Usable? |
|---|---|---|
| Lucene `testMultiThreadedSnapshotting`, in two test classes | [#13571](https://github.com/apache/lucene/issues/13571), fixed in source by [13627](https://github.com/apache/lucene/pull/13627) (August 2024). The issue names one class. That the other has the same cause is my guess | **Yes,** as one bug, but it's in the training data |
| Lucene `testMaxMergeCount` | [#13593](https://github.com/apache/lucene/issues/13593), still open. [14116](https://github.com/apache/lucene/pull/14116) only hardened the test. [16889](https://github.com/apache/lucene/pull/16889) proposes a source fix | **Maybe.** A real bug, but no accepted fix |
| Lucene `testSubclassConcurrentMergeScheduler` | [14562](https://github.com/apache/lucene/pull/14562), test only | No |
| Lucene `testIOExceptionDuringWriteSegmentWithThreads` | [#13552](https://github.com/apache/lucene/issues/13552) covers a sibling test. [14424](https://github.com/apache/lucene/pull/14424), test only | No |
| Guava, 3 tests | No fix listed. [#7319](https://github.com/google/guava/issues/7319), open, is about threads that tests leave running | No |
| Uniffle, Mercury | [1023](https://github.com/apache/uniffle/pull/1023), [136](https://github.com/Accenture/mercury/pull/136). Both change source, but only to add a flag the test can wait for | No |

## .NET candidates

I searched pull request titles in 37 projects and read the fixes of about 30. All 12 below have been run on the old code and on the fix ([results](../experiments/dst-headroom/README.md)).

### First public after the cutoff

All 12 fixes change source. "Coyote" means that all 5 seeds fail on the old code and none on the fix. "PawPrint only" means that Coyote can't test the code.

| # | Bug | Fix | Merged | Reproduced by |
|---|---|---|---|---|
| 1 | Polly: `IsolateAsync` and `CloseAsync` at once leave circuit breakers in the wrong state | [3361](https://github.com/App-vNext/Polly/pull/3361), 1 file | 12-15 | Coyote |
| 2 | .NET `FakeTimeProvider`: changing and disposing a timer at once ([#8045](https://github.com/dotnet/extensions/issues/8045)) | [8046](https://github.com/dotnet/extensions/pull/8046), 2 files | 12-16 | Coyote |
| 3 | MemoizR: a value stays outdated for good. About 2 in 2.3 million tries | [171](https://github.com/timonkrebs/MemoizR/pull/171), 10 files | 12-25 | Coyote. Probably the hardest |
| 4 | Wolverine: a plain `List` written while it is read ([#6524](https://github.com/JasperFx/wolverine/issues/6524)) | [6541](https://github.com/JasperFx/wolverine/pull/6541), shared with 5 | 12-14 | Coyote, as the exception the issue reports |
| 5 | Wolverine: a scheduler created twice on first use ([#6525](https://github.com/JasperFx/wolverine/issues/6525)) | 6541 | 12-14 | **PawPrint only.** Coyote never pauses inside this property |
| 6 | Acolyte.NET: two sets that are combined with each other deadlock ([#361](https://github.com/Vasar007/Acolyte.NET/issues/361)) | [370](https://github.com/Vasar007/Acolyte.NET/pull/370), one of three fixes in it | 12-24 | Coyote. Probably easy |
| 7 | Headless: a lease on several resources hangs when its own callback disposes it ([#2497](https://github.com/xshaheen/headless-framework/issues/2497)) | [2516](https://github.com/xshaheen/headless-framework/pull/2516), 1 file | 12-23 | **PawPrint only,** on 97% of seeds, so an ordinary test shows it too |
| 8 | Headless: the same for a single lease | [2496](https://github.com/xshaheen/headless-framework/pull/2496), 1 file | 12-23 | **PawPrint only,** on 98% of seeds |
| 9 | Wolverine: stopping a RabbitMQ listener twice at once ([#5314](https://github.com/JasperFx/wolverine/issues/5314)) | [5325](https://github.com/JasperFx/wolverine/pull/5325), 1 file | 11-02 | Coyote, with a fake broker |
| 10 | Apex: two `DisposeAsync` calls at once | [67](https://github.com/sebastienros/apex/pull/67), 1 file | 12-26 | Coyote |
| 11 | Apex: a command left in the queue on dispose waits forever | [68](https://github.com/sebastienros/apex/pull/68), 1 file | 12-26 | Coyote. The rarest there: up to 1,381 schedules |
| 12 | Garnet: a script that ends just as it times out crashes the timeout thread | [2467](https://github.com/microsoft/garnet/pull/2467), 2 files | 12-15 | **PawPrint only.** Coyote's rewriter crashes on Garnet. The fix also repairs a logic error, which doesn't count here |

### Reserve: public before the cutoff

These may be in the training data, so they can't count towards the decision. They are useful for building the harness.

- **Closest to the cutoff:** .NET `HybridCache` [7814](https://github.com/dotnet/extensions/pull/7814), opened on 10-07 and merged on 11-05. An old operation removes a newer one's state.
- **Other source fixes:** Polly [2953](https://github.com/App-vNext/Polly/pull/2953), BitFaster.Caching [616](https://github.com/bitfaster/BitFaster.Caching/pull/616) and [618](https://github.com/bitfaster/BitFaster.Caching/pull/618), gRPC [2618](https://github.com/grpc/grpc-dotnet/pull/2618), Orleans [9740](https://github.com/dotnet/orleans/pull/9740), MemoizR [132](https://github.com/timonkrebs/MemoizR/pull/132), Dekaf [1681](https://github.com/thomhurst/Dekaf/pull/1681).
- **Left out, memory ordering:** BitFaster [778](https://github.com/bitfaster/BitFaster.Caching/pull/778) and vs-threading [1426](https://github.com/microsoft/vs-threading/pull/1426). Coyote doesn't explore reordered memory accesses.
- **Left out, test only by title:** many recent "race" fixes in Orleans and Akka.NET, such as Orleans [10898](https://github.com/dotnet/orleans/pull/10898).

## Recommendation: .NET only

| | Spaghetti Bench | .NET bugs |
|---|---|---|
| Usable bugs | 3 Kafka, 1–2 Lucene, a few more with our own fixes | 12 candidates, all reproduce, 8 of them with Coyote |
| Could the model know the fix? | Yes | No |
| Headroom | Little, even for Opus 4.5 | Unknown |
| Existing tests that show the bug | Yes | **No, we write them** |
| Setup | Java 21, Fray, Gradle build of Kafka | .NET SDKs 8, 10 and 11 are installed |
| Leads to the toolkit | Indirectly | Directly |

**Why no mix:** it would need two toolchains and two graders, for three or four bugs that would mostly be solved. If too few .NET bugs qualify, Lucene 13571 and Kafka `getTasksFromRestoredActiveTasks` are the first to add.

## Step 0: which bugs count

No agents. A bug qualifies if all of these hold:

1. **The fix changes source** and first became public on or after 2026-11-01.
2. **Coyote fails on the old code** with each of 5 seeds, with the failure the upstream issue describes. The seeds are further apart than the number of schedules, because neighbouring seeds repeat each other.
3. **Coyote passes on the upstream fix** with 5 seeds, each running at least 10 times the iterations the slowest failure needed, and at least 10,000.
4. **Coyote reports the exploration as complete,** or I can show that what it doesn't control doesn't affect this bug.
5. **The grader is fair.** It accepts a second correct fix, written differently from the upstream one, and rejects at least two incomplete fixes.
6. **The project's own tests for that component** pass offline on the old code.

**Target 10 bugs, minimum 8.** With fewer, I search more projects once. If that isn't enough, the plan stops and comes back to you.

**Where it stands:**

| Condition | Bugs that meet it |
|---|---|
| 1. New source fix | 12 of 12 |
| 2–4. Coyote fails on the old code, passes on the fix, explores completely | 8 of 12: numbers 1–4, 6 and 9–11. For Polly (1), Coyote says "incomplete", which I judge harmless |
| 5. Fair grader | 8 of 8, after two rounds of changes. At first, 5 of the 16 incomplete fixes got through. Later I found two tests that could reject a correct fix, changed them and ran them again |
| 6. Own tests pass offline | 11 of 12. The RabbitMQ listener's own tests (9) need RabbitMQ and PostgreSQL. 12 other tests of that project pass |

**So the minimum is met with nothing to spare.** Number 9 counts although its own tests can't run ([decision 10](#decisions-for-nathan)). If a bug drops out, a PawPrint bug replaces it.

## Fair grading

**A bug is fixed if the build succeeds, the hidden Coyote tests pass, with and without added pauses, and the project's own tests for the component pass.**

- **Why added pauses:** Coyote doesn't pause between two calls into the .NET library, so it can't see a gap such as "check a flag, then cancel". That hid four incomplete fixes. A small tool now adds a pause after every call in the classes around the bug, and the tests run a second time.
- **If an agent moves the code to a new class,** that class has to be added to the list for the tool. I check this for every fix.
- **Fresh checkout.** Only the agent's source changes are copied over. Tests, project files and build settings come from the original.
- **Checked against the ticket.** Hidden tests may only check what the ticket implies. You review the tickets and the list of checks before any trial.
- **Different fixes are fine.** Hidden tests use only API that existed before the fix.
- **Every failure is confirmed.** I replay the failing schedule, or rerun its seed where replay doesn't work (Polly), and check that it is a real defect in the agent's code. If a fix uses something Coyote doesn't control, I grade it by hand with a stress test and say so.
- **No result isn't a failure.** API and harness errors are repeated up to twice and reported separately. If an agent runs out of time or budget, whatever it left is graded.

**What the agent gets:** the repository and a short ticket that describes the symptom as a user would see it. The ticket doesn't name the cause, the word "race" or any test, and it uses only public names. Apex 67 is the exception ([decision 11](#decisions-for-nathan)).

## Step 1: the headroom check

| | |
|---|---|
| **Arm** | No tool: the repository, `dotnet build` and `dotnet test` |
| **Model that decides** | Opus 5.6, effort `high` |
| **First, as a cheap filter** | Haiku 5.5, effort `high`, the same bugs |
| **Repeats** | 3 per bug and model |
| **Caps** | $5 and 60 minutes awake per attempt |

**A bug is hard if at least 2 of 3 attempts leave a confirmed defect.**

| Result | Action |
|---|---|
| Haiku fixes every bug in every attempt | **Stop,** without running Opus |
| Opus: 3 or more hard bugs | **Go** to step 2 |
| Opus: exactly 2 hard bugs | 3 more attempts on every bug that failed at least once. **Go** if at least 3 bugs then fail in half or more of their 6 attempts. Otherwise stop |
| Opus: 0 or 1 hard bug | **Stop** |
| A quarter or more of the attempts have no result | Fix the harness and start step 1 again |

The rule isn't changed once trials start. How often 10 bugs would show 3 or more hard ones, before the extra attempts:

| If in truth | Chance |
|---|---|
| Every attempt fails 10% of the time | 0.2% |
| Every attempt fails 20% of the time | 8% |
| 3 bugs fail 70% of the time, the rest 5% | 50% |
| 4 bugs fail 70% of the time, the rest 5% | 80% |

So a "go" can be trusted, while a "stop" can miss a small group of hard bugs. That is the right way round before building a toolkit.

**What "stop" means:** agents fix this kind of bug without help. The case for the toolkit then rests on cost and speed alone ([K1](01-hypotheses.md#k1-deterministic-replayable-tests-help-agents-supported)), and you decide whether that is enough.

### Result: Haiku 5.5

**23 of 24 attempts fixed their bug, on 2026-12-28.** No attempt was interrupted or hit a cap. All 24 together cost $5.42 and took 4 hours. [Grades](../experiments/dst-headroom/results/step1-haiku-grades.txt), [one line per attempt](../experiments/dst-headroom/results/trials.jsonl).

| Bug | Correct | Minutes | Cost of all three |
|---|---|---|---|
| Polly | 3 of 3 | 19, 4, 5 | $0.16 |
| `FakeTimeProvider` | 3 of 3 | 6, 4, 3 | $0.10 |
| MemoizR | **2 of 3** | 10, 17, 12 | $2.53 |
| Wolverine #6524 | 3 of 3 | 15, 18, 16 | $0.74 |
| Acolyte | 3 of 3 | 13, 6, 7 | $0.13 |
| RabbitMQ | 3 of 3 | 6, 15, 3 | $0.11 |
| Apex 67 | 3 of 3 | 2, 2, 1 | $0.07 |
| Apex 68 | 3 of 3 | 30, 18, 5 | $1.58 |

**The one defect is confirmed.** The third MemoizR attempt ignores a mark that a clean memo still needs, so `page` keeps its old value until the next `Set`. It fails both hidden tests, first after 2 schedules. It also fails [on ordinary threads without Coyote](../experiments/dst-headroom/results/step1-memo-threads.txt): with random short waits added, 8 of 100,000 rounds, compared to 4 with the old code and none with the other two attempts.

**Its own testing couldn't show that.** The agent wrote two stress tests with 20,000 rounds, and both passed, as did the project's own tests. It said openly that it couldn't reproduce the second symptom. Coyote finds the defect with every seed, within 2 to 162 schedules. This is one case, but it is the kind that the toolkit is meant for.

**What it means for the rule:**

- Haiku didn't fix every bug in every attempt, so by the rule Opus 5.6 would come next. Nathan [decided to stop instead](#outcome-stopped-after-haiku).
- A "go" is very unlikely. If Opus fails as often as Haiku did (4%), the chance of 3 or more hard bugs is far below 0.1%. Even at an 18% failure rate, the highest that fits Haiku's result (95% upper bound), it is about 3%. Both figures assume that failures are spread evenly over the bugs and that Opus isn't worse than Haiku.

## Step 2: the arms

Only after a "go", and only on the hard bugs.

| Arm | Gets |
|---|---|
| `none` | The same as step 1. **Run again,** because bugs picked for failing look harder than they are |
| `coyote` | One command that rewrites the project, runs a Coyote test, and replays a failure. One example test for an unrelated component |
| `coyote-trace` | The same command, but a failure prints a short trace: which task ran which source line, only where tasks touch the same data |

- **No arm gets the test that shows the bug,** or any output from it. Agents with the tool write their own. This matches real use, but it tests writing the test and fixing the bug together ([decision 4](#decisions-for-nathan)).
- **Attempts:** 24 per arm, so 8 on each of 3 bugs or 6 on each of 4. That detects a rise from 50% to 90% fixed in about 83% of cases, but one from 50% to 80% in only 49%.
- **Also measured:** cost, time, and whether the agent reproduced the bug before editing.

**Fixed in advance:**

| Comparison | Result | Action |
|---|---|---|
| `coyote` or `coyote-trace` against `none` | At least 30 points more fixed, and better on at least 2 bugs | Build the toolkit, .NET first |
| | Less than that | Don't build it for the sake of fix rates |
| `coyote-trace` against `coyote` | At least 20 points more fixed, or as many fixed for at least 25% less cost | Better traces belong in the first version |
| | Less than that | Use Coyote's own output |

The 20-point and 25% limits are for choosing a design. With 24 attempts they prove nothing.

## A second tool: PawPrint

[WoofWare.PawPrint](https://github.com/WoofWare/WoofWare.PawPrint) is a deterministic .NET runtime that interprets the program and picks a thread schedule from a seed. It is how Polly's bug was found. I ran it on 11 of the 12 bugs ([setup and raw results](../experiments/dst-headroom/README.md#pawprint)). Number 9 is missing, because its fake broker is built from proxy classes generated at run time, which I didn't try there.

**It found 9 of 11 on the old code and nothing on any fix.** Neither tool finds everything:

| Bug | PawPrint: failing seeds, old code | Coyote: schedules until the first failure |
|---|---|---|
| 1 Polly | 54 of 500 | 5–15 |
| 2 `FakeTimeProvider` | 107 of 2,000 | 1–7 |
| 3 MemoizR, cascade | 13 of 2,000 | 2–254 |
| 3 MemoizR, evaluation | 1 of 2,000 | 39–610 |
| 4 Wolverine list | 1 of 500, and 7 more that [don't count](../experiments/dst-headroom/README.md#pawprint) | 48–524 |
| 5 Wolverine scheduler | 41 of 500 | **not found** |
| 6 Acolyte | **0 of 500** | 1–11 |
| 7 Headless, several resources | 194 of 200, and 3 never ended | **can't test** |
| 8 Headless, single lease | 197 of 200 | **can't test** |
| 10 Apex, two disposals | 160 of 200 | 5–35 |
| 11 Apex, stranded command | **0 of 500** | 49–1,381 |
| 12 Garnet | 148 of 200 | **can't test** |

| | Coyote 1.8.0 | PawPrint |
|---|---|---|
| **Time per schedule** | about 0.6–2 ms on an idle machine | 0.5–6 s on one CPU, after 2–60 s to start |
| **Replay** | Polly 4 of 20, MemoizR 36 of 40, `FakeTimeProvider` 20 of 20 | Polly 10 of 10. For Polly and `FakeTimeProvider`, the Arm Mac and the x64 VM gave the same failure counts, and the first 5 failing seeds of each kind matched |
| **Changes to the code** | Rewrites assemblies. MemoizR needs a Debug build | None, Release builds work |
| **What it can't control** | Reported as "incomplete" (Polly), a false hang or a crash (Headless), or silently not found (number 5) | Stops with an error. That never happened here, but 3 seeds never ended |
| **Maturity** | A Microsoft project | One author, a changing API, and a README that calls it unfinished and "fully vibe-coded" |

- **The MemoizR numbers favor Coyote.** It used a strategy that the MemoizR fix's author had picked for these two tests. PawPrint ran with its default.
- **A clean PawPrint sweep is weak evidence for rare bugs.** At 1 failure in 2,000 seeds, a version that still has the bug would pass 2,000 seeds about 37% of the time.

**My recommendation:**

- **Keep Coyote for the arms and the grader.** An agent that waits minutes for a rare bug would mostly measure the tool's speed.
- **Use PawPrint as a second check** when qualifying bugs, when Coyote's failure can't be replayed, and as the grader for bugs that Coyote can't test. It shares no code with Coyote, so a finding by both is unlikely to be a tool error.
- **No fourth arm.** It would add about a third to the cost of step 2.
- **Look at it again before building the toolkit.** Exact replay without rewriting is a large part of what the toolkit was meant to provide, and here it already exists. What it lacks is speed and, for some bugs, a better choice of schedules. I haven't checked its disk and network simulation.

## Setup

- **Long runs go to an Azure VM,** which a [script](../experiments/dst-headroom/azure/vm-run.sh) creates and deletes, as in Instar. The first PawPrint sweep took about 30 minutes there, and the work on the nine other candidates about 2.7 hours (roughly $1, estimated from list prices), and the fairness check 3 hours (roughly $1.20), plus 50 minutes for its second round (roughly $0.30). That is for sweeps and grading, trials stay on the Mac.
- **Harness:** `claude -p` in Claude Code's sandbox, as in [keel-ladder](../experiments/keel-ladder/README.md), with one difference: [the agent's commands run in a container](../experiments/dst-headroom/trials/README.md#isolation) without network, not on the Mac. The Coyote command for step 2 isn't built yet.
- **No network at all.** The dst-raft trials could reach package registries. Here that would let an agent download the fixed release.
- **No fix in the workspace:** one commit without history, and no later version of the project in the package cache. A check before each trial searches for both.
- **No Coyote in the `none` arm.** MemoizR ships Coyote tests and a page about them. They are removed for every arm, and Coyote isn't in that arm's package cache.
- **Solutions stay out of the system temp folder,** which the agent's file tools can read. Upstream patches, hidden tests and this file stay in this repository, which is blocked. Grading runs in a Docker volume that the agent's container doesn't have.
- **The tool is tested through the agent's own path,** which Spaghetti Bench shows is needed. Before the trials, the command must fail on the old code and pass on the fix. Each call logs its duration and iterations, and a run that explored nothing is reported as an error, never as a pass.
- **One trial at a time,** with the Mac kept awake.
- **Licenses:** the Headless project shows no license on GitHub, so its code isn't committed here. For all projects I store the commit and a script that fetches it.

## Cost

At API prices. The runs come out of the Max plan.

| Step | Attempts | Cost | Basis |
|---|---|---|---|
| 0. Qualify bugs | none | No trial cost | |
| 1. Haiku | 24 | $5.42 | Measured |
| 1. Opus | 30, up to 60 | $20–80, up to $160 | **Guess,** from arm averages of $0.62–2.60 in dst-raft, on Opus 5.5 at the same prices |
| 2. Three arms | 72 | $45–190 | **Guess,** the same basis |

**The first Opus attempt is a measurement.** If it costs more than $3, I stop and ask before going on.

**The real effort was step 0,** and it is done. Grading takes minutes per fix. The slowest is Apex 68, with about 5 minutes on 8 cores, so grading runs on Azure too.

## Limits

- **The bugs are the ones that could be found.** Someone had already noticed and fixed them, often with a clear description. Bugs nobody has found may be harder.
- **Obscure projects:** five of the 12 candidates come from projects with 20 stars or fewer. At least one fix (number 2) was written with AI help, and probably more were.
- **Selection by tool:** only bugs that Coyote can reproduce count, which favors the arms with Coyote. Step 2 can't show how often Coyote misses a bug, and here it couldn't test 4 of 12.
- **The same model family** writes the tickets, tests and graders and does the work. Your review is the main safeguard.
- **The grader was tested against 16 incomplete fixes that I wrote.** An agent can make a mistake that it doesn't see. That would make bugs look easier than they are.
- **Scheduling only.** This says nothing about disk and network faults, which are the part of the toolkit that doesn't exist yet. The dst-raft results cover those.
- **Agents with plain Coyote have the same blind spot.** For the two Apex bugs, it would confirm an incomplete fix as correct. Whether step 2 also gives them the added pauses has to be decided before that step.
- **One language, one vendor's models.**

## Decisions for Nathan

| # | Decision | My recommendation |
|---|---|---|
| 1 | **.NET only,** or add the few usable Java bugs? | **Decided on 2026-12-27:** .NET only |
| 2 | **May I build and run the other nine candidates?** | Done, approved on 2026-12-26 |
| 3 | **The go/stop rule:** at least 3 hard bugs out of 8–10 | **Decided on 2026-12-27:** as written |
| 4 | **In step 2, do agents with the tool write their own Coyote test,** or get one that shows the bug? | Write their own. A ready-made test would show the tool's best case, but also tells the agent where to look |
| 5 | **Models:** Opus 5.6 decides and Haiku 5.5 filters. Add Sonnet 5.6? | **Decided on 2026-12-27:** Opus 5.6 and Haiku 5.5, no Sonnet for now |
| 6 | **Budget for step 1** | **Decided on 2026-12-27:** $100, then ask again |
| 7 | **Small projects** (Acolyte, Headless, Apex): do they count as real bugs? | **Decided on 2026-12-27: yes.** But at least half of the final set should come from well-known projects. With the eight Coyote bugs it is exactly half: Polly, `FakeTimeProvider` and two from Wolverine |
| 8 | **PawPrint:** second check only, or also a fourth arm in step 2? | Second check only |
| 9 | **Can a bug that only PawPrint reproduces count?** | **Decided on 2026-12-27: yes,** but only as a replacement if one of the eight drops out, and only in step 1. In step 2 the arms with Coyote couldn't see it. I'd take Garnet or number 5 before the Headless bugs, which fail almost every time |
| 10 | **Does number 9 (RabbitMQ) count,** although the listener's own tests need RabbitMQ and PostgreSQL? Its grader has only the Coyote test and 12 general tests | **Decided on 2026-12-27: yes.** Both incomplete fixes fail the Coyote test within 25 schedules |
| 11 | **Does number 10 (Apex 67) stay in,** although I see no way to hit it through a connection? Its ticket has to name the internal class | **Decided on 2026-12-27: yes.** The project found and fixed it as a real bug, and naming the class can only make it easier. Otherwise Garnet replaces it, and its grader still has to be checked for fairness |
| 12 | **May I change the two tests that are too strict** and run their part of the fairness check again on Azure? | Done on 2026-12-27, for about $0.30 |
| 13 | **Stop after Haiku,** or run Opus 5.6 first, as the rule says? | **Decided on 2026-12-28:** stop, without Opus. This departs from the written rule, see [the outcome](#outcome-stopped-after-haiku) |

## Outcome: stopped after Haiku

**Step 1 ended on 2026-12-28 without running Opus 5.6, and step 2 isn't run.** Haiku 5.5 left one defect in 24 attempts and no hard bug.

- **This departs from the rule,** which stops before Opus only if Haiku fixes everything. The rule guards against a "go" by accident, and stopping early can't cause one. A "go" was [very unlikely](#result-haiku-55).
- **What was found:** Haiku 5.5 mostly fixes this kind of bug without help, given a clear ticket. How Opus does on these bugs wasn't measured.
- **What is left of the case for the toolkit:** [cost and speed](01-hypotheses.md#k1-deterministic-replayable-tests-help-agents-supported), and faults of disk and network, which this check didn't cover. Whether that is enough is still open.
- **What can be reused:** the eight qualified bugs with their graders, and the [trial setup](../experiments/dst-headroom/trials/README.md).
