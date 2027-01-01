# 08: DST as the Main Line (proposal)

- **Status (2027-01-01):** the [language question is closed](11-conclusion.md), and evaluating this toolkit is the next step. These are discussion notes from 2026-12-26. The headroom check they ask for has been done, with real .NET bugs instead of Spaghetti Bench, and [stopped after Haiku 5.5](09-dst-headroom.md#outcome-stopped-after-haiku), which fixed the bug in 23 of 24 attempts. Whether to build the toolkit is still open. The evaluation stays in this repo, and a toolkit would get its own
- **Why now:** the [testing ladder](06-testing-ladder.md#outcome) and [vague specs](07-vague-specs.md#outcome) both stopped because agents left too few defects. Deterministic simulation testing (DST) is the one idea here with a clear measured gain ([K1](01-hypotheses.md#k1-deterministic-replayable-tests-help-agents-supported))
- **Background:** [docs/08](../docs/08-dst-on-existing-frameworks.md) explains DST, its three layers, and the Go and .NET tools

---

## The short version

1. **Make DST the main line,** as a toolkit for existing platforms rather than a new language.
2. **Use seams and inserted code together:** seams for time, disk and network, rewriting for scheduling.
3. **First find real bugs that current agents still fail to fix.** Spaghetti Bench looked ideal, but [has problems](#spaghetti-bench-what-the-repo-shows) that have to be solved first.
4. **Language ideas come second,** as attributes or a library on top of the toolkit.

## What we know about DST and agents

From 42 standard-prompt trials on a Raft store ([dst-raft](../experiments/dst-raft/README.md)), Opus 5.5:

- **Cheaper and faster:** 0.6× the cost and half the time of ordinary chaos tests.
- **Hardly more fixes:** 21 of 21 against 20 of 21, so near the ceiling.
- **Only as good as the fault model:** control agents twice found bugs that the simulator couldn't produce.
- **Agents can build their own.** Control agents often wrote a small deterministic test, and one wrote a simulator. A toolkit has to beat that.

## Toolkit design

### Seams or inserted code?

| Job | Approach | Why |
|---|---|---|
| Time, disk, network, randomness | **Seams** (interfaces with a simulated version) | Faults need meaning there, such as "this `sync` failed, so those bytes are lost" |
| Scheduling of threads and async code | **Rewriting** (IL in .NET, bytecode on the JVM, source in Go) | Nobody wants to wrap every `await`. Only the test copy is rewritten, and production runs the original |
| Leaks | **An analyzer and a replay check** | Run each seed twice and compare the traces. A difference means something isn't controlled |

### Platforms

Checked on GitHub on 2026-12-26, unless marked.

| Platform | Exists | Missing |
|---|---|---|
| .NET | [Coyote](https://github.com/microsoft/coyote): rewrites IL to control scheduling. Active, v1.8.0 on 2026-12-15 | Realistic disk and network simulation |
| JVM | [Fray](https://github.com/cmu-pasta/fray): controls thread scheduling. Active, v0.9.3 on 2026-11-29 | The same |
| Go | `testing/synctest`: time only. [gosim](https://github.com/jellevandenhooff/gosim): full simulation, but no commits since 2024-12-10. Forks exist (not checked) | Maintained control of scheduling |
| Rust | [madsim](https://github.com/madsim-rs/madsim), [turmoil](https://github.com/tokio-rs/turmoil), [shuttle](https://github.com/awslabs/shuttle), all with commits in 2026 | Least |
| Node | Single-threaded, so the easiest. [fast-check](https://fast-check.dev/docs/advanced/race-conditions) reorders promises | Disk and network simulation |

"Missing" comes from project descriptions and one search per topic, not a full survey. Causalia (.NET, docs/08) claims storage adapters and hasn't been tried.

### What would be new

- **Good fault models** for disk and network. The `kvlog` and dst-raft disks are a start: torn writes, bytes lost by a failed `sync`, names and contents that become durable separately.
- **One agent-friendly command on every platform:** run seeds, replay one, and get a short readable trace.
- **.NET first,** on top of Coyote, is the current suggestion.

## Language ideas not explored yet

Nathan's idea: let the language tell agents what to test, which edge cases matter and which mutations to run. Keel already has `property`, `example`, `ensures` and `keel harden` ([docs/06](../docs/06-design-sketch-agent-native-language.md)). New is **code that carries its own test obligations**. An obligation has to be checkable by the toolchain, or it's only a prompt in a comment.

| Idea | Example | Check |
|---|---|---|
| **Declared assumptions** (most promising) | `assumes reopened_only_after_crash` | The simulator breaks the assumption on purpose, and callers that rely on it get a warning |
| Declared failure modes | `append` can fail partway | The toolchain generates these failures in tests |
| Required cases | `must_test "crash during compact"` | Open until a linked test fails when that code is broken |
| Domain mutations | "Removing any `sync` must break a test" | A mutation run |

- **Why assumptions first:** in the vague-specs runs, one agent noticed that its store was only safe if the disk was reopened after a crash. It said so only in its final message, where the next session wouldn't see it ([details](../experiments/keel-ladder/vague-specs/README.md#a-gap-in-the-hidden-cases)).
- **No new language needed:** all four could be attributes or a library in C#, Go or TypeScript.
- **Limit:** an agent that writes its own obligations keeps its own blind spots.

## Other experiments worth running

| Order | Experiment ([docs/07](../docs/07-research-paths-and-experiments.md)) | Why |
|---|---|---|
| 1 | DST on real code | The likeliest place for agents to still fail |
| 2 | F: mutants as prompts | Uses existing libraries, whose tests may have gaps. About $15 in the [roadmap](02-roadmap.md#experiments-in-order) |
| 3 | A: long horizon | The biggest open question, but expensive. The five-session runs showed no regressions |
| Later | G: error formats, D: Dafny | Agents already do well on small tasks like these |

---

## Spaghetti Bench: what the repo shows

[Spaghetti Bench](https://github.com/cmu-pasta/spaghetti-bench) (CMU PASTA Lab, [blog post](https://pastalab.org/spaghetti-bench/blog.html) of February 2026) has agents fix Java concurrency bugs: 28 small programs and 11 bugs from Kafka Streams. Read at commit `62a1cfe`. None of its code has been run.

**Published results on the Kafka bugs:** the five models in the blog fixed 13–33% without Fray and 7–44% with it. That looked like room for improvement. Much of it may not be:

1. **5 of the 11 bugs have no confirmed fix.** The task file marks three as "no fix available", one whose patch "did not fix the concurrency issue", and one where "Fray finds another bug with the patch".
2. **Some bugs are in the test, not in Kafka.** Of the six upstream patches, two change only the test and one changes the test and one line of source.
3. **Grading runs the test in the agent's own workspace.** I saw no step that restores the original test, so an agent could pass by changing it. The prompt only forbids changing thread and iteration counts, or behavior "significantly".
4. **Over a quarter of the attempts have no trace.** The published data lists 469 traces for 660 Kafka attempts, and the rates count the rest as failures. The reason isn't known: timeouts and setup errors are both possible.
5. **The arm "without Fray" still gets Fray's stack trace and output** in the prompt. It only lacks the tool. So the comparison is about checking a fix, not about finding the bug.
6. **The bugs are about thread scheduling.** Disk and network fault models wouldn't matter, so the arm "Fray plus fault models" doesn't fit this benchmark. "Fray plus better traces" does.

### The 11 bugs

Successes per published trace, all six models together:

| Bug | With Fray | Without | Upstream fix | Usable? |
|---|---|---|---|---|
| `DefaultStateUpdater_getTasksFromRestoredActiveTasks` | 9/29 | 3/24 | [18607](https://github.com/apache/kafka/pull/18607), source, 1 line | **Yes** |
| `KafkaStreams_notAddThreadWhenError` | 15/23 | 11/19 | [18765](https://github.com/apache/kafka/pull/18765), source | **Yes** |
| `GlobalStreamThread_throwStreamsExceptionOnStartup` | 13/18 | 12/18 | [16914](https://github.com/apache/kafka/pull/16914), source | **Yes** |
| `DefaultStateUpdater_resumeStandbyTask` | 4/15 | 2/15 | [18253](https://github.com/apache/kafka/pull/18253), test and 1 line of source | Maybe |
| `DefaultStateUpdater_throwIfAddingStandbyAndActiveTaskWithSameId` | 15/19 | 15/20 | 18253, the same patch | Maybe |
| `DefaultTaskExecutor_unassignTaskWhenRequired` | 0/25 | 0/21 | [16941](https://github.com/apache/kafka/pull/16941), test only | Doubtful |
| `StreamThread_notCloseTaskOnInvalidPidMapping` | 2/22 | 0/19 | [18418](https://github.com/apache/kafka/pull/18418), test only, and Fray still finds a bug | Doubtful |
| `DefaultTaskManager_returnFromAwaitOnInterruption` | 12/20 | 9/22 | Patch didn't fix it | Needs our own fix |
| `DefaultTaskManager_blockOnAwait` | 8/26 | 13/25 | None | Needs our own fix |
| `StreamThread_changeStateAtStartClose` | 0/22 | 0/19 | None | No |
| `DefaultTaskExecutor_setUncaughtStreamsException` | 0/25 | 0/23 | None | No |

"Usable" is my reading of the patches, not a test. The repo also lists 10 more real-world bugs (Lucene 5, Guava 3, Uniffle 1, Mercury 1) that aren't in the published set.

### Practical points

- **License:** the README says MIT, but the repo has no license file.
- **Grading:** 5,000 iterations of Fray's `pos` scheduler on one test method. No failure counts as fixed.
- **Setup:** Java 21, Fray and a Gradle build of Kafka, or their Docker image. This Mac (M4, 16 GB of memory, 63 GB of free disk) has Java 17 and a running Docker (Colima, arm64). Whether their image runs on arm64 isn't known.
- **Harness:** theirs uses the OpenHands SDK and an API key. Ours runs `claude -p` in a sandbox, so only the tasks and the grading would be reused.
- **The fixes are public** and older than current models, so models may remember them. Trials need the network blocked, and the workspace must not contain later Git history.

## Next step

**Done:** the plan for a headroom check is [09-dst-headroom.md](09-dst-headroom.md), and [its outcome](09-dst-headroom.md#outcome-stopped-after-haiku) is recorded there. This is what it was asked to settle:

1. **Which bugs count.** Confirm each by running Fray on the original code (must fail) and on a known fix (must pass). This needs no agents.
2. **How to grade fairly:** restore the original test, except where the test is what's wrong, and check more than the one test method.
3. **Whether enough bugs are left.** With only 3–5, add bugs from the unpublished set, or find real .NET bugs for Coyote, which would lead straight to the toolkit.
4. **Models, repeats and the rule for going on,** fixed before any trial.
5. **Arms, if there is headroom:** no tool, Fray, and Fray with better traces. The first arm shouldn't be given Fray's output.
6. **Cost.** Unknown until one trial has been measured. A dst-raft trial cost $0.35–3.71.
