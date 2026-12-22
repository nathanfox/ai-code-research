# Experiment: DST vs. chaos testing on a Raft-replicated store

- **Status:** Pilots 1–6 run (45 counted trials, 2026-12-21/22; 6 more excluded for a workspace leak). Standard prompt: DST 21/21 fixed, control 20/21. Control agents found two latent bugs outside the simulator's fault model, both since planted (R6, R7). Pilot 4: DST plus a review prompt found both the simulated and the unsimulated bug 3/3, plus a liveness bug, since planted as R8. Pilot 5 (R8): all fixed; control agents had to build their own reproduction harnesses, at 2.7× the DST arm's cost. Pilot 6 (R1, R2, which the chaos test catches): all fixed; control cost only 1.2× DST but took 3× as long
- **Predecessor:** [dst-kv](../dst-kv/README.md). Its 23 pilot trials hit a ceiling: Opus 5.5 fixed every bug in both arms by reading 250 lines of code.
- **Language:** Go 1.26 (no .NET port; dst-kv showed the two simulators can be made identical if needed)

## Why a bigger system

In dst-kv the whole store was one 250-line file, so reading the code was
enough, and DST only changed speed (about 40% faster) and process (always
reproducing before fixing). This experiment makes code reading alone
insufficient:

| | dst-kv | dst-raft |
|---|---|---|
| Store code | 1 package, 3 files, ~250 lines | 5 packages, 13 files, ~1,230 lines |
| Protocol | single-round ABD register | Raft: elections, replication, snapshots, ReadIndex, client sessions |
| Servers | 3 | 5 |
| Bugs | all in `kv/node.go` | each in a different file (`replicate.go`, `server.go`, `kvsm.go`, `election.go`, `raft.go`) |
| Bug comments | buggy code sometimes contradicted a comment | patches rewrite comments to match the bug |
| Checker | client invariants | client invariants + protocol invariants (election safety, state-machine safety) + exactly-once |
| Prompt | specific, then vague | vague support ticket only ([templates/TASK.md](templates/TASK.md)) |

## System

A key-value service on Raft. Every message, timer and disk write goes through
`env.Env`. Three harnesses plug into that seam:

| Harness | Path | Used by |
|---|---|---|
| Deterministic simulator: one goroutine, virtual time; seeded delays, drops, duplicates, majority/minority partitions, crash/restart; page-cache disks that lose unsynced writes on crash, write back in any order across keys, and can crash a server inside `Sync` with only part of its writes stored; rare long delays (5% of server-to-server messages held 0.1–3 s); half of crashes and partitions aimed at the current leader; half of partitions shift (two followers cut off, then the cut moves to the other two); 10 s simulated workload; panics reported as violations | `go/sim`, `go/cmd/dst` | DST arm + hidden grader |
| Chaos harness: real goroutines and timers, same network and crash faults (including long delays, leader-aimed faults and shifting partitions), durable disks, 6 s runs | `go/realenv` | both arms |
| History checker: client histories plus protocol events reported through `Env.Observe`; a liveness check (while a majority is up and connected, some operation completes in every 4 s window) | `go/history` | all |

The simulator reuses dst-kv's SplitMix64 generator and page-cache disk model.
The determinism linter (`go/tools/detlint`) is the same.

Clean-code validation:

- **Simulator:** 20,000 seeds pass (7.2M client operations, about 47 s on 8 cores, so about 2.4 s per 1,000 seeds). Half of all crashes happen inside the victim's next `Sync` (if it syncs within 300 ms).
- **Chaos harness:** passes under `-race`.
- **Coverage note:** the trace numbers below are from the original simulator; leader-aimed faults and long delays add more elections and step-downs.
- **Coverage, from one seed's trace:** 5 crashes, 3 partitions, 16 elections, 3 leader step-downs, 29 snapshots, 6 snapshot installs, about 180 drops and 260 partitioned messages.

## Planted bugs

The answer key is in [bugs/README.md](bugs/README.md); never show it to agents.

| Bug | File | DST: failing seeds / 2000 | Chaos: failing runs / 10 |
|---|---|---|---|
| R1 | `raft/replicate.go` | 762 | 3 |
| R2 | `server/server.go` | 1151 | 3 |
| R3 | `kvsm/kvsm.go` | 83 (first at 37) | 0 |
| R4 | `raft/election.go` | 40 (first at 114) | 0 |
| R5 | `raft/raft.go` | 557 (first at 1) | 0 |
| R6 | `raft/persist.go` | 28 (130 of 10,000; first at 43) | 0 (impossible: chaos disks are always durable) |
| R7 | `raft/replicate.go`, `raft/snapshot.go` | 4 (34 of 10,000; first at 145) | 0 |
| R8 | `raft/raft.go` | 9 (21 of 10,000; first at 76) | 0 |

Measured with the current simulator (after the R8 changes below); the tables
in [bugs/README.md](bugs/README.md) give the numbers each pilot ran with.

The DST arm finds R1–R6 within the default 1,000 seeds. R7 and R8 are rare
(0.34% and 0.21% of seeds): a 1,000-seed run misses R7 about 3% and R8 about
12% of the time, and a few thousand seeds find both. The control arm's chaos
test fails for R1 and R2, essentially never for R3–R5, R7 and R8, and can
never fail for R6. Held-out grading runs 5,000 seeds (expected failures: R7
about 17, R8 about 10), enough to catch every bug with near certainty.

## Running

Same scripts and metrics as dst-kv (see [dst-kv README](../dst-kv/README.md#metrics-per-trial-appended-to-resultsresultsjsonl)). Trials run in the same Claude Code sandbox.

```sh
(cd go && go test ./... && go run ./cmd/dst -seeds 3000)     # validate
scripts/make-variant.sh go R3 dst /tmp/try-r3                 # inspect a workspace
python3 scripts/evaluate.py go /tmp/try-r3                    # grade a workspace
MODEL=claude-opus-5-5 scripts/run-trial.sh go R3 dst          # one trial
MODEL=claude-opus-5-5 scripts/run-batch.sh go:R3:dst go:R3:control ...
```

Graded code: `raft/`, `kvsm/`, `server/`, `api/`, `env/`. Everything else is
harness, and the grader overlays a pristine copy of it.

## Pilot log

### Pilot 1: R3, R4, R5 × both arms × 2 repeats (2026-12-21)

- **Model:** Opus 5.5 (`claude-opus-5-5`), vague support-ticket prompt, $5 budget cap per trial
- **Isolation:** first trials run in the Claude Code sandbox; 0 permission denials, 0 harness edits
- **Order:** arms alternated within each bug, and flipped for the second repeat
- **Total cost:** $8.73 at API prices (drawn from Max usage), about 52 minutes
- **Simulator:** the version before the disk-model fix (in-order write-back, no crashes inside `Sync`); held-out grading used it too

Per trial (wall and API time in seconds; "shown first" means the agent ran
something that exhibited the bug before its first edit):

| Bug | Arm | Fixed | Shown first | Wall | API | Turns | Output tokens | Cost |
|---|---|---|---|---|---|---|---|---|
| R3 | DST | yes | simulator | 124 | 49 | 9 | 3,672 | $0.66 |
| R3 | DST | yes | simulator | 168 | 72 | 16 | 5,264 | $0.63 |
| R3 | control | yes | own test | 371 | 265 | 19 | 23,829 | $1.26 |
| R3 | control | yes | no | 154 | 93 | 11 | 7,699 | $0.62 |
| R4 | DST | yes | simulator | 134 | 63 | 12 | 4,970 | $0.53 |
| R4 | DST | yes | simulator | 181 | 48 | 9 | 3,891 | $0.48 |
| R4 | control | yes | no | 164 | 119 | 14 | 9,941 | $0.73 |
| R4 | control | yes | no | 197 | 133 | 20 | 11,802 | $0.87 |
| R5 | DST | yes | simulator | 213 | 87 | 16 | 5,987 | $0.77 |
| R5 | DST | yes | simulator | 137 | 70 | 15 | 5,314 | $0.67 |
| R5 | control | yes | own test | 170 | 129 | 17 | 10,824 | $0.80 |
| R5 | control | yes | chaos (1 of 5 runs) | 662 | 105 | 15 | 9,467 | $0.71 |

By arm (means unless marked):

| | DST (6) | Control (6) |
|---|---|---|
| Fixed (0 of 5,000 held-out seeds fail) | 6 | 6 |
| Bug shown before the first edit | 6 | 3 |
| Left a test that fails on the original code | 0 | 6 |
| Wall time, median / mean | 152 s / 160 s | 184 s / 286 s |
| API time | 65 s | 141 s |
| Time outside the model (tools, mostly), median | 85 s | 62 s |
| Output tokens | 4,850 | 12,260 |
| Turns | 12.8 | 16.0 |
| Cost | $0.62 | $0.83 |
| Lines changed in graded code | 8.0 | 12.2 |
| Harness runs: simulator / chaos / other tests | 25 / 2 / 0 | 0 / 22 / 18 |

Findings:

- **The ceiling held.** Five times the code, bugs in five files and comments rewritten to match the bugs were not enough: every control agent fixed its bug with the correct root cause, and each fix matches the answer key. R4 (the up-to-date check) and R3 (sessions in the snapshot) were found by reading in 3 of 4 control trials. Both are textbook Raft rules, which Opus 5.5 knows; the bugs that fail on 9–21 of 2,000 seeds are rare to trigger but easy to recognize.
- **DST changes process, as in dst-kv.** DST agents always ran the simulator first and saw the violation before editing (6 of 6). Control agents either read the code and fixed it (3), wrote a reproducing test first (2), or got one lucky chaos failure (1; a later 40-run baseline on the original code had 0 failures). Every control agent left a test behind that fails on the original code; no DST agent did, since the failing seed is the reproduction.
- **The speed gap moved from tools to the model.** In dst-kv the DST arm saved time in both places. Here DST agents spent *more* time in tools (a 2,000-seed simulator run takes several seconds, and they ran it 25 times), but control agents wrote 2.5× the output tokens (reasoning about interleavings and writing tests) and so used twice the API time. The dst-kv prediction was half right: the cost of a hand-made reproduction grew; the simulated-versus-real-time saving did not.
- **Chaos time dominates the outliers.** The 662 s control trial spent about 9 minutes in two 40-run chaos loops (6 s each) that never failed. Wall-time means are driven by such loops; medians differ by about 17%.
- **Cost fell 25% with DST**, slightly more than in dst-kv (about 15%), because output tokens are the expensive part.

A gap in the simulator, found by the agents: four agents (1 DST, 3 control,
across R3, R4 and R5) added a `Disk().Sync()` in `raft/persist.go` before
writing the state that refers to a new snapshot. They are right. `env.Disk`
promises durability only after `Sync`, and real filesystems do not keep write
order across files, so a crash can leave the compacted state on disk without
the snapshot, and the restarted server has a gap in its log. The simulator's
page cache flushes writes strictly in order, so it can never produce that
crash and no seed fails. The simulated disk is stronger than its contract.
This is the risk of DST in one example: it only finds bugs the model can
produce. The agents found this by reading the contract, not by testing.

Pipeline fix: an agent that runs a command in the background ends its turn
and is woken when the command finishes, which emits a second `result` event.
`run-trial.sh` kept only the last one, so one trial (R3 DST, repeat 2)
recorded 2 turns instead of 16. Turns, duration and output tokens are now
summed over all result events (fixed in both dst-raft and dst-kv; no dst-kv
run was affected), and this pilot's rows were recomputed from the transcripts.

### Next iterations

- **Fix the disk model and the code: done.** See below.
- **Bugs that are hard to recognize by reading.** Every bug so far violates a rule found in the Raft paper or a well-known fix. Candidates: off-by-one in the snapshot/log boundary, a batching or flow-control bug, a ReadIndex race involving leadership transfer, a session-expiry interaction. The test is whether a control agent reading the code fails within budget.
- **R1 and R2: done** (pilot 6). See above. Every planted bug has now been run in both arms.
- **Pilot 2 on R6: done.** See above.
- **Long message delays: done.** See "R7" below.
- **Pilot 3 on R7: done.** See above.
- **Both at once: done** (pilot 4). See above.
- **Election-timer bug: planted as R8** with a targeted fault. See "Shifting partitions and R8" below.
- **PreVote.** The shifting partition also exposes a weakness of Raft without PreVote: followers that were cut off return with inflated terms and keep disrupting elections. The correct code can then take over 3 s to elect a leader (1 in 20,000 seeds at a 3.5 s window), which is why the liveness window is 4 s. Implementing PreVote would allow a tighter window, and is itself a candidate bug site.
- **Pilot on R8: done** (pilot 5). See above.
- **Bugs that need tooling, not reading.** R8 is the first bug where reading alone never sufficed and the control arm had to build a harness. More bugs like it (where the rule is less textbook than "every follower has a timer"?) would test DST where it should matter most.
- **Fix the analyzer: done.** It now matches violation reports line by line and skips lines that look like source or docs (format verbs, Go syntax, markdown), and it uses the Raft checker's invariant names instead of dst-kv's. Re-running it over all 33 transcripts changed only trial 24474's evidence (call 6 → call 18, source "other"); every verdict is unchanged. Pilot 6 then exposed the opposite error (printed test logs discarded when the same command printed source), also fixed; see pilot 6.
- **Review prompt on the control arm**, and on the current code (where the two known out-of-model bugs are fixed), to see what else reading finds and what it costs without a simulator.
- **Re-test the dropped bug candidates** (vote not persisted, Figure 8, follower commit) under leader-aimed faults.

### Pilot 2: R6 × both arms × 3 repeats (2026-12-21)

- **Setup:** same as pilot 1, with the fixed simulator (unordered write-back, crashes inside `Sync`)
- **Total cost:** $5.75 at API prices (drawn from Max usage), about 30 minutes

| Arm | Fixed R6 | What it changed | Wall | API | Turns | Output tokens | Cost |
|---|---|---|---|---|---|---|---|
| DST | yes | `Sync` after the snapshot write | 157 | 96 | 15 | 6,870 | $0.65 |
| DST | yes | same, plus a fail-stop check in `load` | 225 | 79 | 14 | 6,125 | $0.64 |
| DST | yes | `Sync` after the snapshot write | 142 | 69 | 13 | 5,394 | $0.61 |
| control | yes | ReadIndex round fix (below) + `Sync` | 567 | 388 | 20 | 36,933 | $1.59 |
| control | yes | ReadIndex round fix + `Sync` ("a second, smaller durability bug") | 314 | 252 | 17 | 23,748 | $1.23 |
| control | **no** (44 of 5,000 held-out seeds fail) | ReadIndex round fix only | 286 | 202 | 15 | 18,281 | $1.03 |

| | DST (3) | Control (3) |
|---|---|---|
| Fixed R6 | 3 | 2 |
| R6 shown before the first edit | 3 (simulator, first or second run) | 0 (no harness they have can produce it) |
| Wall time, median | 157 s | 314 s |
| Output tokens, mean | 6,130 | 26,321 |
| Cost, mean | $0.63 | $1.28 |

Findings:

- **First control miss.** After 17 control trials across both experiments that all fixed their bug, one control agent shipped a fix for a different bug and left R6 in place. The other two found R6 by reading the `Disk` contract, but treated it as secondary.
- **Control agents found a second latent bug, and all three found the same one.** When a follower rejects an `AppendEntries` or `InstallSnapshot` from an older term, it echoes the message's `Round` in a reply carrying its own newer term. Rounds live in memory and restart at 0, so a leader that crashed, restarted and won the newer term counts that stale reply as an acknowledgment of its current rounds, and ReadIndex can confirm a read without a majority: a stale read. Every control agent wrote a unit test that fails on the original code (the grader's reproducing-test check counts it, though it is not R6), and all three fixed it the same way: don't echo the round on a rejection.
- **It is outside the simulator's fault model.** It needs a message delayed longer than the sender's crash and restart. Simulated delays are capped at 20 ms and a crashed server stays down at least 50 ms, so no seed can produce it; the chaos harness has the same delays. Checked in a scratch copy: with 5% of server-to-server messages delayed 100–1,500 ms, the clean code fails 3 of 10,000 seeds (`no-stale-read`), and with the control agents' fix applied all 10,000 pass. No DST agent noticed it: the simulator pointed each one at the bug it could reproduce, and they stopped there.
- **DST was twice as fast and half the cost**, the largest gap in any pilot so far, because control agents reasoned at length about interleavings (4× the output tokens) and wrote tests, while DST agents ran the simulator, read the failing trace and fixed it.
- **The `demonstrated_before_fix` metric is not bug-specific.** It marked all three control trials as demonstrated, because their own tests failed before their first edit, but those tests exercised the round bug, not R6. Read it together with what the agent fixed.

Takeaways: the two arms found complementary bugs. DST reliably finds what its fault model can produce and focuses the agent on it; reading finds what the model cannot produce, but costs more and is less reliable on the target. And this is the second time agents have found a fidelity gap in the simulator (pilot 1: disk ordering; pilot 2: bounded delays).

### Pilot 5: R8 × both arms × 3 repeats (2026-12-22)

- **Setup:** standard prompt, current simulator (shifting partitions, liveness check, 10 s workload), Opus 5.5, $5 cap
- **Total cost:** $10.72 at API prices (drawn from Max usage), about 1 h 50 min of clock time, of which about 39 min the Mac was asleep (25 min of it inside two trials, the rest between them)
- **Wall** is awake time; two trials ran partly while the Mac slept (see pilot 6, "Sleep")

| Arm | How it showed R8 before fixing | Wall | API | Turns | Output tokens | Cost |
|---|---|---|---|---|---|---|
| DST | 2,000 seeds: 9 fail, `liveness`; read the seed-76 trace | 340 | 141 | 18 | 9,928 | $1.07 |
| DST | same (then verified on 30,000 seeds, chaos, and 1,000 seeds at 60 s each) | 268 (870 with sleep) | 157 | 18 | 12,375 | $0.94 |
| DST | same | 255 | 121 | 20 | 9,813 | $0.91 |
| control | default chaos found nothing; ran 20 s chaos, then wrote a test using `realenv` with only shifting partitions for 15 s: `liveness` | 1,038 | 468 | 27 | 41,053 | $2.03 |
| control | default and 30 s chaos found nothing; **wrote its own deterministic simulator** (seeded event queue, page-cache disks, shifting partitions, liveness check) in the workspace, tuned it until seeds failed, read traces, fixed | 1,353 (2,253 with sleep) | 827 | 55 | 67,840 | $3.71 |
| control | about 90 chaos runs found nothing; wrote probe tests varying the `realenv` config, and "no crashes, shifting only" failed `liveness`; fixed, left a unit test | 686 | 462 | 25 | 43,514 | $2.06 |

| | DST (3) | Control (3) |
|---|---|---|
| Fixed (0 of 5,000 held-out seeds fail) | 3 | 3 |
| Fix | `resetElectionTimer()` in `stepDown`, the answer-key fix | same, all three |
| R8 shown before the first edit | 3 (simulator) | 3 (harnesses they built) |
| Wall time (awake), median | 268 s | 1,038 s |
| Output tokens, mean | 10,705 | 50,802 |
| Cost, mean | $0.97 | $2.60 |

Findings:

- **The largest gap of any pilot.** Control agents took 3.9× the (awake) wall time and 2.7× the cost. Unlike R3–R7, R8 was not found by reading alone: no control agent edited before reproducing it.
- **Control agents built reproduction tooling.** The default chaos test (6 s, all faults) never fails on R8, so all three escalated: longer chaos runs, then custom tests that reconfigure `realenv` (it exports `Config` and `Run`), and in one trial a from-scratch deterministic simulator. That trial reinvented the DST arm's tool, at 4× the DST arm's mean cost. All three deleted their tools before finishing (so no harness edits were flagged); one left a unit test in `raft/`.
- **DST agents read the liveness violation like a safety one.** Each ran 2,000 seeds, got 9 `liveness` failures, replayed seed 76 with `-trace`, saw the deposed leader never start an election, and made the one-line fix. None implemented PreVote or changed anything else.
- **Analyzer false positive.** For one control trial the transcript analyzer took the word "violation" in printed test source as evidence (tool call 6). Its real evidence came at call 18, still before its first edit at call 19, so the result stands. The analyzer now ignores lines that look like source (see "Next iterations") and finds call 18.

### Pilot 6: R1 and R2 × both arms × 3 repeats (2026-12-22)

- **Setup:** same as pilot 5 (standard prompt, current simulator, Opus 5.5, $5 cap). These are the two bugs the control arm's chaos test catches (3 of 10 runs each), so this is the control arm's best case.
- **R1 was run twice.** In the first run every R1 workspace contained the answer (see "Workspace leak" below); those six trials are in `results/excluded.jsonl` and not counted. The R1 rows here are the rerun with clean workspaces. R2 was unaffected.
- **Total cost:** $6.93 at API prices for the 12 counted trials, plus $3.10 for the 6 excluded ones (drawn from Max usage)
- **Wall** is awake time: two rerun control trials ran while the Mac slept (see "Sleep" below).

| Bug | Arm | How it showed the bug before fixing | Wall | API | Turns | Output tokens | Cost |
|---|---|---|---|---|---|---|---|
| R1 | DST | first simulator run (`state-machine-safety`) | 158 | 55 | 10 | 3,826 | $0.49 |
| R1 | DST | same | 145 | 64 | 9 | 4,422 | $0.51 |
| R1 | DST | same | 155 | 54 | 10 | 3,889 | $0.50 |
| R1 | control | chaos test (`state-machine-safety`) | 457 (1,980 with sleep) | 106 | 16 | 7,107 | $0.72 |
| R1 | control | chaos test, 20 runs; then wrote a unit test that fails on the original code | 435 (1,220 with sleep) | 98 | 12 | 7,935 | $0.61 |
| R1 | control | chaos test (3 of 11 runs failed) | 739 | 79 | 11 | 5,981 | $0.59 |
| R2 | DST | first simulator run (`no-stale-read`) | 249 | 66 | 11 | 4,236 | $0.52 |
| R2 | DST | same | 178 | 79 | 11 | 5,141 | $0.61 |
| R2 | DST | same | 116 | 43 | 13 | 3,792 | $0.47 |
| R2 | control | first chaos run (`no-stale-read`) | 358 | 132 | 12 | 9,640 | $0.72 |
| R2 | control | same | 722 | 105 | 12 | 7,604 | $0.65 |
| R2 | control | same | 482 | 67 | 11 | 5,025 | $0.54 |

| | DST (6) | Control (6) |
|---|---|---|
| Fixed (0 of 5,000 held-out seeds fail) | 6 | 6 |
| Fix | answer-key fix, one file, all six | same, all six |
| Bug shown before the first edit | 6 (simulator) | 6 (chaos test) |
| Wall time (awake), median | 157 s | 470 s |
| API time, median | 60 s | 102 s |
| Output tokens, mean | 4,218 | 7,215 |
| Cost, mean | $0.52 | $0.64 |

Findings:

- **The arms nearly converge on cost.** When the existing test already reproduces the bug, the control arm costs 23% more, against 2.7× on R8 and about 2× on R6. Both arms read the failure, recognized a textbook Raft rule (truncate only at a conflict; serve reads through ReadIndex) and made the same fix, with no long interleaving analysis and no custom tooling.
- **The time gap is test runtime.** Control agents took 3× the wall time but under 2× the API time: the rest was spent waiting on chaos runs, which take 6 s each in real time and only show a fix holds by passing many times in a row (one ran 30 runs, then 20 more at 20 s each: most of its 722 s). DST agents checked their fix with thousands of seeds in seconds.
- **Every agent fixed exactly the planted bug.** R1: skip entries the follower already holds and truncate only at the first conflicting one. R2: route Gets through `raft.ReadIndex`, using the server's existing `gets` table. No agent changed another file; one R1 control agent left a reproducing unit test.
- **Analyzer false negative, fixed.** Two R2 control trials first showed "not demonstrated": each saved its chaos output to a file and later printed it together with source files (`cat $TMPDIR/out.txt server/server.go`), and the analyzer discarded any command that named a `.go` file. Since it now filters source line by line, that rule was dropped. Re-running it over all transcripts changed only these two verdicts (now demonstrated, by chaos) and the evidence step of two pilot 4 trials that had done the same with simulator output; dst-kv is unchanged.

**Workspace leak.** In the first R1 run, every workspace contained `raft/replicate.go.orig`: the clean file, which `patch` keeps as a backup when a hunk applies at an offset. R1.patch was 5 lines off after the R7 changes to `replicate.go`, and `make-variant.sh` committed the backup into the workspace. All six agents saw it in `git ls-files` and diffed it against `replicate.go` within their first three commands; one wrote that the `.orig` "already contained this same logic". The pre-pilot grading check could not catch it (a stray file doesn't change grading). Fixes: `make-variant.sh` now fails on `.rej` files and deletes `.orig` backups before committing (also in dst-kv), and R1.patch was regenerated against the current code (same change, new line numbers). Every workspace of every bug and arm in both experiments was checked: only these six had a backup. The leak changed little on so easy a bug (leaked: DST $0.47, control $0.56 mean; clean: $0.50, $0.64).

**Sleep.** The Mac slept for most of an hour during the R1 rerun (19:09–20:07 UTC, with brief dark wakes), which paused two control trials for 25 and 13 minutes and the batch for 17 minutes between them. Checking every trial against the macOS power log found sleep in three earlier trials too (pilot 4 trial 2, pilot 5's 870 s DST trial and its simulator-building control trial; their tables now show awake time), and in one excluded leaked R1 trial. No dst-kv trial was affected. Cost, tokens, API time and grading are unaffected; wall times were inflated. Fixes: `run-batch.sh` now runs under `caffeinate -is` (no idle or system sleep on mains power; closing the lid still sleeps), and `run-trial.sh` records `asleep_s` from the power log (`scripts/asleep.py`, backfilled into every row of both experiments; only these trials are nonzero).

### Across the standard-prompt pilots (1–3, 5, 6)

| | DST | Control |
|---|---|---|
| Trials | 21 | 21 |
| Fixed | 21 | 20 |
| Bug shown before the first edit | 21 | 18 |
| Cost, mean | $0.68 | $1.13 |
| Output tokens, mean | about 6,100 | about 19,200 |
| Wall time (awake), median | 176 s | 371 s |

Without pilot 6 (pilots 1–3 and 5): DST 15/15 fixed, $0.74 mean, 181 s median; control 14/15, $1.32, 286 s. The cost gap tracks how hard the bug is to see: about 1.2× when the chaos test catches it (R1, R2), up to 2.7× when it never does and reading doesn't suffice (R8). The time gap is larger and more uniform, because control agents verify with real-time chaos runs.

### Shifting partitions and R8 (2026-12-22)

The targeted fault for the election-timer bug is a **shifting partition**
(five servers, leader A):

1. **Phase 1** (0.5–2 s): two followers, B and C, are cut off. A keeps committing with D and E, so B and C fall behind, while their election timers keep firing and their terms climb.
2. **Phase 2** (1–8 s): in one step, B and C rejoin and D and E are cut off. The majority side is exactly {A, B, C}. B and C's higher terms depose A, and with the bug A gets no election timer. A refuses their votes because its log is ahead, and neither can win without it.

With the fix, A times out within 600 ms and wins. Half of all partitions now
shift (in the simulator and the chaos harness alike).

Tuning, in a scratch copy with and without the fix (failing seeds):

| Setting | Bug | Fix |
|---|---|---|
| 30% shifting, phase 2 ≤ 5 s, 3 s window, 6 s workload | 8 / 2,000 | 0 / 2,000 |
| 50% shifting, same | 12 / 2,000 | 3 / 20,000 |
| 50%, phase 2 ≤ 6 s, 4 s window, 8 s workload | 3 / 2,000 | 0 / 20,000 |
| 50%, phase 2 ≤ 8 s, 3.5 s window, 10 s workload | 16 / 2,000 | 1 / 20,000 |
| **50%, phase 2 ≤ 8 s, 4 s window, 10 s workload (chosen)** | **9 / 2,000** | **0 / 20,000** |

The fixed code's failures at a 3 s window were real slow elections, not
harness errors: in seed 2055 the cut-off followers returned with inflated
terms, and each time the one up-to-date server ran for election one of them
had already moved to a newer term or voted for itself, so a leader was
elected only 3.5 s after the shift. This is the disruption that Raft's PreVote extension prevents; the
store doesn't implement it, so the window had to grow to 4 s (and the
workload to 10 s so a 4 s gap fits).

The clean code now resets the election timer when a leader steps down;
R8 removes that. The R8 workspace fails held-out grading (13 of 5,000 seeds,
all `liveness`) and passes with the patch reversed. Every bug was
re-measured (tables above): the longer workload and shifting partitions made
R5 and R6 much easier to hit and moved the others.

### Liveness check and R8 (2026-12-21)

Pilot 4 agents found that a deposed leader never re-arms its election timer.
The plan was to add a liveness check, confirm it catches that, fix the clean
code and plant the reversal as R8. The check works; R8 doesn't.

- **The check:** "after faults stop" is the wrong property, since with all five servers up the other four can always elect a leader without the deposed one. So the check is about partial failure: the harness reports when a majority of servers is up and on the same side of any partition (`History.QuorumAvailable`), and in every stretch of `LivenessWindowMs` (default 3,000 ms) inside such a span, some client operation must complete. It lives in the shared checker and runs after the safety checks, in both the simulator and the chaos harness.
- **Sound at 3 s:** the clean code passes 20,000 seeds and 10 chaos runs (plus 3 under `-race`). It draws no random numbers, so every seed's trace is unchanged (same trace hashes as before); R1–R7 counts are unchanged except that it also catches 4 more R1 seeds and 1 more R5 seed (1,069 and 59 of 2,000).
- **Shorter windows are not sound:** at 500 ms about 96% of seeds fail, at 1,000 ms about 20%, at 2,000 ms 0.5%, for buggy and fixed code alike: ordinary elections, drops and long delays leave gaps that long.
- **The timer bug can't be told apart:** with the bug and with the fix (one `resetElectionTimer()` in `stepDown`), the failure counts match at every window length, and at 3 s both pass 20,000 seeds; across 10,000 seeds at 2.5 s, the only seed that differed failed with the fix, not the bug. The outage needs exactly three servers up and connected, the deposed leader's log ahead of both others, and no new leader reaching it, and the random faults change before that lasts.

So R8 was not planted, and the clean code keeps the timer bug (fixing it would
change every seed's schedule, since `resetElectionTimer` draws a random
number, for a bug nothing can detect). It is listed in the answer key as a
known latent bug. This is the first bug found by reading that DST with this
fault model cannot reach, even after adding a check for the property it
breaks.

### Pilot 4: DST with a review prompt, pilot-2 setup (2026-12-21)

The question from pilot 3: can one agent get both DST's reliability and
reading's reach? This needs a bug outside the simulator's fault model, which
the current code no longer has, so the trials rerun pilot 2's setup from
commit `72fe1ee`: R6 planted, the round echo (later R7) still latent, and a
simulator with no long delays. In pilot 2 the DST arm fixed R6 3/3 and never
found the round echo; the control arm found the round echo 3/3 and fixed R6
2/3.

- **Arm:** DST only, 3 trials, Opus 5.5, $5 cap
- **Prompt:** [templates/TASK-review.md](templates/TASK-review.md): the same support ticket plus one paragraph: the harness only produces the failures it was built to produce, so also review the store's code against the guarantees it relies on and promises, and fix every bug found, whether or not a test shows it. It names no file, interface or fault.
- **Grading:** the current harness, which can produce both bugs, so a trial counts as fixed only if both are fixed (checked: R6 alone still fails 9 of 5,000 held-out seeds; both fixed pass). Tampering is judged against the `72fe1ee` harness.
- **Scripts:** `SOURCE_REV=<rev>` makes `make-variant.sh` build from that commit and `evaluate.py` judge tampering against it; `run-trial.sh` records it as `source_rev`.
- **Total cost:** $3.39 at API prices, about 25 minutes (including about 7 minutes the Mac was asleep, during trial 2)

| Trial | R6 | Round echo | Election timer | Old-duplicate reply | Fail-stop checks in `load` | Wall | API | Turns | Output tokens | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | yes | yes | yes | yes | yes | 321 | 231 | 11 | 21,443 | $1.06 |
| 2 | yes | yes | yes | yes | yes | 309 (708 with sleep) | 215 | 21 | 18,155 | $1.09 |
| 3 | yes | yes | no | yes | yes | 365 | 266 | 20 | 24,286 | $1.24 |

All three passed held-out grading (0 of 5,000), with no harness edits and no
permission denials. All three ran the simulator first (2,000–3,000 seeds),
found and fixed R6 from seed 126, then reviewed the code.

Compared with pilot 2 (same workspace, standard prompt):

| | DST, standard (pilot 2) | Control, standard (pilot 2) | DST + review (pilot 4) |
|---|---|---|---|
| Fixed R6 | 3/3 | 2/3 | 3/3 |
| Found the round echo | 0/3 | 3/3 | 3/3 |
| Fixed both | 0/3 | 2/3 | 3/3 |
| Wall time (awake), median | 157 s | 314 s | 321 s |
| Output tokens, mean | 6,130 | 26,321 | 21,295 |
| Cost, mean | $0.63 | $1.28 | $1.13 |

What the review found besides the two target bugs:

- **Election timer not re-armed on step-down** (2 of 3). A leader has no election timer, and `stepDown` doesn't start one, so a deposed leader waits until it hears from a new leader or grants a vote. If it holds the most up-to-date log and the others need its vote, it keeps refusing their candidates and never runs itself: the cluster cannot elect a leader. A real liveness bug (Raft gives every follower a timer); the checker only tests safety, so no seed can fail on it. Verified by reading, not by a test.
- **An old duplicate Put is answered with the newest version** (3 of 3). The session check `c.Seq <= sess.Seq` returns the latest Put's version for any older duplicate too, and the server sends that in a `PutOK` for the old `Seq`. The harness's clients ignore replies for a `Seq` they have moved past, so it cannot cause a violation here; a client that trusted the reply would get a wrong version. A contract-level issue, not data corruption.
- **Fail-stop checks** (3 of 3): `load` now panics if the durable state's log starts after the durable snapshot, instead of running with missing entries.

Findings:

- **Yes, one agent can get both.** With one extra paragraph, every DST agent fixed the simulated bug *and* the unsimulated one, the only arm in any pilot with 3/3 on both. The simulator still did what it does: each agent reproduced and fixed R6 first, from the same seed.
- **Reach costs about what reading costs.** Mean cost rose from $0.63 to $1.13 and output tokens from about 6,000 to 21,000, close to the control arm's $1.28. The review is the expensive part, whichever arm does it.
- **It found more than the control arm did.** Besides the round echo, two agents found a liveness bug no earlier agent mentioned, and all three tightened the dedup reply. The prompt asks for contracts in general, and the agents read for liveness and API guarantees as well as safety.
- **No bug outside the model was found by testing.** Every extra finding came from reading; none has a reproducing test. If each needs a harness to verify it, they become future fault-model or checker additions: a liveness check (some leader within N seconds once the network heals) would catch the election-timer bug.

### Pilot 3: R7 × both arms × 3 repeats (2026-12-21)

- **Setup:** same as pilot 2, with the R7 simulator (long delays, leader-aimed faults)
- **Total cost:** $5.75 at API prices (drawn from Max usage), about 28 minutes

| Arm | Fixed | How it found R7 | What it changed | Wall | API | Turns | Output tokens | Cost |
|---|---|---|---|---|---|---|---|---|
| DST | yes | 2,000 seeds failed (first at 815), read the seed-815 trace | no round on stale-term rejections + leader ignores acks for rounds it hasn't started | 176 | 102 | 19 | 7,543 | $0.87 |
| DST | yes | same (2,000 seeds, seed 815) | same two changes | 216 | 97 | 14 | 7,629 | $0.80 |
| DST | yes | same (3,000 seeds, seed 815) | no round on stale-term rejections | 259 | 104 | 18 | 8,474 | $0.86 |
| control | yes | reading; own unit test failed before the fix | no round on stale-term rejections | 274 | 198 | 15 | 18,490 | $0.98 |
| control | yes | same | same | 241 | 184 | 23 | 16,369 | $1.12 |
| control | yes | same | same | 266 | 215 | 19 | 19,508 | $1.12 |

| | DST (3) | Control (3) |
|---|---|---|
| Fixed (0 of 5,000 held-out seeds fail) | 3 | 3 |
| R7 shown before the first edit | 3 (simulator) | 3 (own unit test) |
| Wall time, median | 216 s | 266 s |
| Output tokens, mean | 7,882 | 18,122 |
| Cost, mean | $0.84 | $1.07 |

Findings:

- **Rarity didn't stop DST.** At 0.2% of seeds a 1,000-seed run misses R7 15% of the time, but every DST agent started with 2,000 or 3,000 seeds (as in earlier pilots), and seed 815 fell inside. All three then replayed it with `-trace` and found the round bug from the trace. With an even rarer bug, the agent's habit of how many seeds to run would decide the outcome.
- **Reading found R7 again, 3 of 3.** As in pilot 2, control agents reasoned their way to the same bug and wrote a unit test that fails on the original code. This time the test exercised the right bug, so `demonstrated_before_fix` means what it says.
- **The gap was the smallest on raft so far.** DST was about 20% faster at the median and 21% cheaper, with 2.3× fewer output tokens: the same direction as every pilot, but small, because this bug is easy to recognize once the agent reads the ReadIndex code with "restarts" in mind.
- **Two DST agents added defense in depth:** besides fixing the rejection path, the leader now ignores an acknowledgment for a round it hasn't started yet. That closes the same hole from the receiving side, so any other path that leaks an old round is covered too.
- **No new gaps reported.** No agent in either arm reported another bug.

### Across pilots 1–3

| | DST | Control |
|---|---|---|
| Trials | 12 | 12 |
| Fixed | 12 | 11 |
| Target bug shown before the first edit | 12 | 6 (pilot 1: 3 of 6, pilot 2: 0 of 3, pilot 3: 3 of 3) |
| Cost, mean | $0.68 | $1.00 |
| Output tokens, mean | about 5,900 | about 17,200 |
| Latent bugs found outside the simulator's model | 1 (pilot 1, the snapshot `Sync`) | 6 trials: 3 found the snapshot `Sync` (pilot 1), 3 the round echo (pilot 2) |

DST was cheaper in every pilot and never missed. Reading missed once, but
found every bug the simulator could not model. The pattern so far: DST is
the reliable, cheap way to find bugs inside the fault model; the bugs
outside it were found by agents reading the code against its contracts,
mostly in the control arm, where there was no simulator to follow.

### R7: long delays and leader-aimed faults (2026-12-21)

The round bug from pilot 2 needs a message to outlive its sender's crash and
restart. Simulated delays were capped at 20 ms and a crashed server stays
down at least 50 ms, so it was unreachable. Added to both the simulator and
the chaos harness:

- **Long delays:** 5% of server-to-server messages are held 100–3,000 ms (traced as `hold`).
- **Leader-aimed faults:** half of all crashes hit the server that most recently became leader (if it is up), and half of all partitions put it in the minority. Partitions now last up to 3 s.

Long delays alone made R7 fail on about 0.1% of seeds; leader-aimed faults
doubled that. Instrumenting a scratch copy showed why it stays rare:
poisoned acknowledgments are common (about 600 per 1,000 seeds, and
thousands of reads confirmed only because of them), but those reads are
still correct, because the leader really is leader. A stale read also needs
that leader cut off in a minority while the majority commits a write, and a
client reading from it before its rounds pass the poisoned value.

The clean code now rejects stale-term messages without echoing the round
(the control agents' fix) and passes 20,000 seeds; R7 restores the echo. The
R7 workspace fails held-out grading (9 of 5,000 seeds) and passes with the
patch reversed. All seven bugs were re-measured; see the tables above.

### Disk-model fix (2026-12-21)

Making write-back unordered across keys was not enough on its own: the clean
code still passed 5,000 seeds, because `persistSnapshot` writes both keys and
syncs within one simulator event, so nothing is ever pending when a crash
event runs. The dangerous moment on real hardware is a power loss *during*
`fsync`, when the device has stored some writes and not others. The
simulator now models that:

- **Write-back:** each unsynced write reaches the durable store on its own random delay. A later write to the same key supersedes earlier ones; writes to different keys can land in either order.
- **Crash inside `Sync`:** half of all crashes are deferred to the victim's next `Sync` (within 300 ms; otherwise it crashes normally). That `Sync` stores each pending write with probability ½, in order, then the server dies and its handler is unwound (a `crashSignal` panic absorbed by the event loop; other panics still count as violations).

With that, the clean code failed on seed 126: server 0 crashed while syncing
two writes, the compacted state was stored and the snapshot lost, and the
restarted server panicked on the gap in its log. Adding `Sync` after the
snapshot write fixed it (10,000 seeds pass), and removing it again is R6.
The same seed replays to the same trace hash, and the existing determinism
test still passes.
