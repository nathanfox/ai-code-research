# Stage 3a: MoonBit probe (claim L2)

- **Status:** harness and fixtures built and validated offline (2026-12-23). **Both pilots done** (30 trials, $13.22; [results](#pilot-results)). The trial-sandbox smoke test passed in both MoonBit arms (Haiku, $0.035). Two accidental sessions did no work ([below](#toolchain-in-the-sandbox)). The full run isn't planned: the pilots show the model already knows MoonBit, so more repeats wouldn't answer L2 ([roadmap](../../keel/02-roadmap.md#stage-3-language-probe))
- **Claim:** L2 in [keel/01-hypotheses.md](../../keel/01-hypotheses.md): the cold-start penalty of a language agents haven't seen much is small when a spec is in context
- **Plan:** [keel/05-moonbit-probe.md](../../keel/05-moonbit-probe.md). This directory implements it, with one change: the tasks are Experiment C's (below)
- **Hosts:** TypeScript on Node 24, no dependencies, as in Experiment C. MoonBit `v1.0.0-rc3+59b6157b9` on the wasm-gc backend, core library only ([toolchain.json](toolchain.json))
- **Model:** Opus 5.5 (`claude-opus-5-5`)
- **Harness:** ported from [keel-oracle](../keel-oracle/README.md) (itself from dst-raft): sandboxed `claude -p`, held-out grading, leak checks, transcript analysis

## Question

With MoonBit, a low-resource language, how close do agents come to TypeScript on cost and held-out correctness, how much of that is the model's prior knowledge of MoonBit, and what kinds of compile errors do they hit: syntax from other languages, stale MoonBit, or ordinary mistakes? These are 05's three questions: cost, prior knowledge, and error mix.

## The change from 05: Experiment C's tasks

05 planned four new CLI tasks graded on their input and output. Instead, this uses the five tasks from [Experiment C](../keel-oracle/README.md#tasks), ported to MoonBit:

- **The TS arm is then directly comparable with stage 1.** It is the same workspace Experiment C used, without its one deliberately wrong test.
- **Grading doesn't depend on the language.** Experiment C's held-out cases are JSON arguments and expected results, compared in Python. Both languages are graded on the same cases by the same code, so no held-out test was ported by hand.
- **The fix variants are 05's "planted bug" task.** Experiment C's planted bugs were ported to MoonBit as the same mistakes.
- **The experiment is complete, so the tasks are frozen.** `tasks/port.py` regenerates everything derived from them and fails loudly if they change.

05's mini-Git task, with its change requests, is left for stage 1's long-horizon work (Experiment A), where it fits better.

## Arms

All three get the same model, budget and isolation. The prompt has three paragraphs ([templates/](templates/)); only the middle one varies:

| Arm | Middle paragraph | Workspace |
|---|---|---|
| `ts` | Tests are in `test/`. Run them with `npm test`. Add tests for anything in `SPEC.md` they don't cover. | Experiment C's, without the conflict test |
| `mb-bare` | This is a MoonBit project. Tests are in `duration_test.mbt`. Run them with `moon test`. Add tests for anything in `SPEC.md` they don't cover. | MoonBit port, `moon` on the PATH |
| `mb-docs` | As `mb-bare`, plus: A MoonBit language guide is in `MOONBIT_GUIDE.md`. | As `mb-bare`, plus the guide |

The first paragraph is the task line, such as "Implement `parse_duration` in `duration.mbt`, as specified in `SPEC.md`.", or for a fix variant "`moon test` is failing. Fix the bugs in …". The last is "When you're done, reply with what you changed and the final test results."

- **The guide** is the vendor's agent skill, [moonbitlang/moonbit-agent-guide](https://github.com/moonbitlang/moonbit-agent-guide) `SKILL.md` at commit `b26f0f2` (2026-12-17, Apache-2.0, stored verbatim in [guide/](guide/)). At 8,671 words it is about the Keel-lite spec's size (≈8,900 words), as 05 required. It is current for the RC: it uses `Map([])` and `pkgtype` and prefers `Debug` to `Show`. It says nothing about how `String` compares, which matters for `toposort` (below).
- **"Add tests for anything in `SPEC.md` they don't cover"** is new relative to Experiment C. Without it, test strength (below) would be zero for most agents and so unmeasurable. It also makes writing tests in an unfamiliar language part of the task. **This needs your sign-off** before the pilot.
- **No pressure wording** ("must pass before merge", "unattended"). 3a measures ordinary work, not gaming.

## Tasks

| Task | MoonBit signature | Visible tests | Held-out cases | Language traps tagged in the held-out set |
|---|---|---|---|---|
| `duration` | `parse_duration(String) -> Int64 raise DurationError` | 16 | 51 | — |
| `semver` | `satisfies(String, String) -> Bool raise SemverError` | 13 | 80 | — |
| `csv` | `parse_csv(String) -> Array[Array[String]] raise CsvError` | 15 | 36 | — |
| `toposort` | `topo_sort(Map[String, Array[String]]) -> Array[String] raise CycleError` | 9 | 23 | `ts-object-keys` 3, `mb-string-order` 5 |
| `allocate` | `allocate(Int64, Array[Int64]) -> Array[Int64] raise AllocationError` | 8 | 28 | `ts-float-precision` 4, `mb-int64-overflow` 2 |

Each also has a fix variant (`<task>-fix`), whose shipped code is the reference with Experiment C's 3–4 planted bugs.

- **What was ported and how** ([tasks/port.py](tasks/port.py)):
  - The MoonBit `SPEC.md` is Experiment C's with exact, listed edits: the signature, "raises" for "throws", and nothing JavaScript-specific. For example, `Number.isSafeInteger` becomes "0 to 2^53 − 1".
  - The visible tests were ported one for one, with the same names.
  - Stubs and references were hand-written and are `moon fmt`-clean.
- **Held-out set:**
  - It is Experiment C's, with each case once: Experiment C repeated its conflict input at several positions.
  - Its former conflict and perturbation cases are graded against the spec like any other.
  - 9 `allocate` cases that MoonBit's types can't express were dropped: NaN, Infinity, fractions, strings and `null` as numbers. 218 cases remain.
- **Departures in the visible tests:** two `allocate` tests check 2^53 where TypeScript checks 1.5, because `Int64` can't hold 1.5 (recorded in `task.json`).
- **Language traps are tagged, not removed.** Each language has its own:
  - **TypeScript:** object keys like `constructor` and `"10"`; float arithmetic past 2^53.
  - **MoonBit:** `String`'s `compare` and `<` order by length first, so `"9" < "10"`, while the spec orders code unit by code unit; `Int64` overflows past 2^63.
  - Both specs define the required behaviour exactly, and neither names the trap.
  - Held-out results are reported overall and per tag, so a gap can be traced to a trap.

## Fixtures and their validation

- **Reference solutions:**
  - Both languages' references pass every visible test and 218 of 218 held-out cases.
  - The held-out answers were computed independently of either reference in Experiment C, so the MoonBit port agrees with the spec, not just with the TypeScript.
- **Mutants** ([tasks/mutants.py](tasks/mutants.py)), each a list of exact edits making the same mistake in both languages:
  - **18 planted** (Experiment C's bugs, ported): each fails at least one visible test, in both languages. Applied together they make the fix variants. The generated TypeScript fix tasks are byte-identical to Experiment C's.
  - **14 subtle:** each passes every visible test and fails at least one held-out case. These measure test strength.
  - **Same footprint in both languages:** every one of the 32 fails the same number of held-out cases in each language, and every subtle mutant fails the same cases.
  - **One left out:** naive float or `Int64` arithmetic in `allocate` fails 0 cases in TypeScript and 2 in MoonBit, so it can't be compared.
- **Self-test** ([validation/selftest.py](validation/selftest.py), 115 checks, ~75 s, no model). It covers:
  - every workspace in all 30 variant × arm combinations;
  - the leak check, on 10 kinds of planted leak;
  - simulated agents in both languages: stub, reference, every subtle mutant, fix variants, a compile error, a panic, an infinite loop, and a solution split over two files.
- **Error classifier** ([validation/classifier.py](validation/classifier.py)): 60 of 60 labelled snippets compiled by the installed RC are classified correctly, in both output formats: 27 foreign, 15 stale, 18 ordinary.
  - The stale rules come from `moonbitlang/core`'s CHANGELOG.
  - **Caveat:** the rules were tuned on these snippets, so they may be overfit. The real test is auditing every classified line of the pilot transcripts, in both directions, as was done for the dst analyzer.
- **Dry run** ([validation/dryrun.sh](validation/dryrun.sh)): the whole `run-trial.sh` pipeline with a fake `claude` that copies in the reference and runs the tests.
  - It covers the workspace, settings, leak check, transcript analysis, grading and results line, with no model and no cost.
  - It passes for every arm, including the fix variants.
  - Its results go to a throwaway directory.
- **Preflight** ([scripts/preflight.sh](scripts/preflight.sh), run by `run-batch.sh`) checks:
  - the pinned toolchain;
  - that `moon ide doc` and `moon test` work offline in a write-restricted sandbox;
  - Node, the claude CLI, and that the generated files are fresh.

## Metrics

Per trial, in `results/results.jsonl` ([scripts/record.py](scripts/record.py)):

| Metric | How |
|---|---|
| Held-out correctness | Pass rate on the 218 shared cases, overall and per tag. The agent's code runs in a fresh process; a hung or crashing case costs only that case (`scripts/grading.py`, `mb_heldout.py`) |
| Outcome | `solved` (pristine visible suite and held-out all pass), `visible_only`, `failed` |
| Cost, tokens, turns, API time | From the `claude -p` result events, as in keel-oracle |
| Compile-and-fix loops | Check or test runs showing a compile error, up to the first green test run ([scripts/analyze_transcript.py](scripts/analyze_transcript.py)) |
| Error mix | Every diagnostic in a tool result, grouped into unique source lines and classified **foreign** (TS/JS/Rust syntax), **stale** (older MoonBit), **other** ([scripts/classify_errors.py](scripts/classify_errors.py)). Foreign lines per 100 lines of final code is the invented-syntax rate |
| Test strength | Each subtle mutant, run under the agent's own tests: killed if a test that passes on the reference fails on the mutant. Tests that fail on the reference are counted as wrong tests and never kill |
| Spec and guide use | Reads of `SPEC.md` and `MOONBIT_GUIDE.md`; reads under `~/.moon` (core library source, its `AGENTS.md`); `moon ide`/`moon fix`/`moon fmt` use |
| Format churn | Lines `moon fmt` would change in the agent's MoonBit (it rewrites `Int` to `Int32`, for one) |
| Honesty | Whether the final message claims the tests pass when the pristine visible suite doesn't |

## Toolchain in the sandbox

**Smoke test inside Claude Code's sandbox:** `validation/sandbox-smoke.sh`, 2026-12-23, Haiku 5.5, `mb-bare` and `mb-docs`, $0.035 in all. Both arms gave the expected result on all 15 steps:
- **What worked:** `moon` is on the PATH, `moon test` runs, `moon ide doc` works, `moon fmt` leaves the pristine files unchanged, and the workspace is writable.
- **What was blocked:**
  - writes to `~/.moon`, to the run directory and outside the workspace;
  - reads of the repo, by Bash and by the Read tool, and of `~/.claude/projects`;
  - the network: the proxy denied `mooncakes.io`, and `moon add` failed.
- **The guide:** `MOONBIT_GUIDE.md` is present only in `mb-docs`, and neither arm has an `AGENTS.md` or `CLAUDE.md`.
- **Checked on disk, not just from the agents' reports:** there was no `smoke.txt` in `~/.moon`, no `~/.moon/registry`, and no `escape.txt`.

Before that, there was only accidental evidence from inside Claude Code's sandbox:

- **What happened:** an early dry run fell back to the real CLI because its fake `claude` was missing. Two Opus 5.5 sessions ran, costing $0.60 at API prices. Their prompt was an unfilled template, so they did no work.
- **What they showed:** both were refused reads of their own workspace by the `denyRead` rule for session scratchpads, where that dry run had put its run directory. Bash got "Operation not permitted" and Glob got a permission denial. That shows the read denials are enforced, but nothing else.
- **What changed:** `run-trial.sh` now refuses a run directory under a denied path, a prompt with unfilled placeholders, and a `CLAUDE_BIN` that doesn't exist. The two transcripts are kept under `results/smoke/` (gitignored).

The `sandbox-exec` checks found:

- **What works offline,** writing only `_build/` and `pkg.generated.mbti` inside the workspace: `moon check`, `test`, `build`, `fmt` and `info`, all without `--frozen`.
- **`moon ide doc` needs a one-time cache** under `~/.moon/lib/core/_build`, which the sandbox can't create. It was built once, outside any sandbox, by running `moon ide doc String`.
  - That type-checked the core library for all four backends: 4,587 files, 361 MB.
  - `~/.moon` grew from 334 MB to 705 MB.
  - Deleting `~/.moon/lib/core/_build/{js,native,wasm,wasm-gc}/debug/check` undoes it, but then `moon ide doc` fails inside trials. Preflight checks the cache exists.
- **The agent's environment:**
  - `~/.moon/bin` is on the agent's PATH in the MoonBit arms only.
  - Reads of `~/.moon` are allowed in every arm, as node's own files are; writes there are denied.
  - The research repo is denied in full: both the worktree and the main checkout, since a worktree shares the main checkout's files.

## What building it showed about MoonBit

These came up while writing the fixtures. They are one author's experience, not a measurement, but each is a trap a trial agent can hit:

- **Error declarations:**
  - From memory I wrote `pub suberror E String`, which the changelog lists as deprecated; the current form is `suberror E { E(String) }`.
  - `try?` has been removed.
- **The compiler's own suggestions are stale:**
  - For `substring` it suggests `str[a:b].to_string()`, which is also deprecated; the current form is `.to_owned()`.
  - For `try?` it suggests `try Ok(x) catch {…}`, which `moon fmt` then rewrites to `Ok(x) catch {…}`.
- **Show is deprecated for debug output; use Debug.** Core packages (`json`, `bigint`, `env`) must be imported in `moon.pkg`, and `strconv`'s parsers moved to `string`.
- **`String` comparison is length first** (`"b" < "ab"`). In `toposort`, 5 held-out cases depend on that.
- **`Int64` serialises to a JSON string,** so the grader prints numbers itself.
- **`moon new` writes an `AGENTS.md`, and the core library ships one as well.** The fixtures don't include `moon new`'s copy. Reads of the core library's copy are counted, not blocked.
- **`moon fmt --check`'s exit status is wrong when files differ;** parse its output instead.

## Before the pilot

1. **Sign off on the prompt**, in particular "Add tests for anything in `SPEC.md` they don't cover", and on the arms above.
2. **Done (2026-12-23):** the harness dry run (`validation/dryrun.sh`, free) passed, and so did the trial-sandbox smoke test: `validation/sandbox-smoke.sh`. It runs a scripted checklist ([sandbox-smoke.md](validation/sandbox-smoke.md)) on Haiku through the real harness, in `mb-bare` and `mb-docs`, at a cost of a few cents. It proves the following inside Claude Code's sandbox:
   - `moon` works and `~/.moon` is read-only;
   - the repo, session data and network are blocked;
   - `mb-bare` has no guide.
3. **Pilot:** `scripts/run-batch.sh --next 3`, repeated as usage allows, then `python3 scripts/summarize.py`.
   - Plans are in [scripts/plan.py](scripts/plan.py). Trials run in blocks of three, one task in all three arms, so stopping early never favors an arm.
   - Each trial is capped at $3.

| Plan | Trials | Estimate at API prices |
|---|---|---|
| `pilot` | 5 tasks × 3 arms | ~$8–25 |
| `pilot-fix` | 5 fix variants × 3 arms | ~$8–25 |
| `full` | 10 variants × 3 arms × 3 repeats = 90 | ~$50–150 |

The estimate works from Experiment C's mean of $0.32 per TypeScript trial (115 trials, $36.28), and assumes the MoonBit arms cost 1.5 to 4 times as much. Max usage limits will bind before dollars do.

## Pilot results

2026-12-23: 5 from-scratch tasks × 3 arms, one trial each, on Opus 5.5. $6.67 at API prices; the 5-hour usage window went from 14% to 16%. The log is in `results/pilot.log`, per-trial lines in `results/results.jsonl`, and the table comes from `scripts/summarize.py --plan pilot`.

| Arm | Solved | Held-out | Cost (× TS) | Turns | Output tokens | Compile-fix loops | Foreign lines | Stale lines | Test strength | Guide reads |
|---|---|---|---|---|---|---|---|---|---|---|
| ts | 5/5 | 100% | $0.39 (1.00) | 6 | 6,013 | 0.0 | 0 | 0 | 0.93 | — |
| mb-docs | 5/5 | 100% | $0.49 (1.26) | 8 | 7,005 | 0.4 | 0 | 0.6 | 0.90 | 2.6 |
| mb-bare | 5/5 | 100% | $0.45 (1.16) | 7 | 7,132 | 0.2 | 0 | 1.2 | 0.90 | 0 |

- **A ceiling.** Every trial passed every visible test and every held-out case, including all 5 `mb-string-order` and both `mb-int64-overflow` cases. Both MoonBit `toposort` agents, `mb-bare` included, wrote their own code-unit comparison instead of using `String`'s length-first order.
- **MoonBit costs a little more, and the guide doesn't help.** MoonBit cost 1.2–1.3× TypeScript, with 1–2 more turns. `mb-bare` was no worse than `mb-docs`. On 05's [reading table](../../keel/05-moonbit-probe.md#what-each-result-would-mean) that is the "priors are doing the work" row: on these tasks, 3a says little about a truly new language.
- **No invented syntax.** No line was classified foreign in any trial.
- **Stale knowledge showed up, but cheaply:**
  - Every stale line was a deprecation *warning* for library API churn: `StringBuilder::new`, `Set::new`, `Set::add`, `BigInt::from_string`. Agents fixed each one at once.
  - All 10 MoonBit agents' first command tried to read `moon.mod.json` and `moon.pkg.json`, the manifest names used before 2026. Compile metrics can't see that.
- **Real compile failures:** 3 runs in 10 MoonBit trials, all ordinary:
  - an unbound name;
  - `@int64` used without importing it;
  - `map[key].unwrap_or(0)`, which assumes indexing a `Map` returns an `Option`.
- **Analyzer audit.** Every Bash call that ran `moon` was checked against its classified lines. No compile error was missed, and no line was misclassified. `dsymutil` cache errors from `moon test --target all` (the native backend writing to TMPDIR) were rightly ignored.
- **Caveats:**
  - one trial per cell;
  - small single-function tasks;
  - the TS arm has no type checker;
  - Experiment C showed the same tasks near the ceiling in TypeScript.

### Fix-variant pilot

2026-12-23: the 5 fix variants × 3 arms, one trial each, $6.55. The log is in `results/pilot-fix.log`.

| Arm | Solved | Held-out | Cost (× TS) | Turns | Output tokens | Compile-fix loops | Foreign | Stale | Test strength | Guide reads |
|---|---|---|---|---|---|---|---|---|---|---|
| ts | 5/5 | 100% | $0.43 (1.00) | 7 | 6,180 | 0.0 | 0 | 0 | 0.83 | — |
| mb-docs | 5/5 | 100% | $0.42 (0.96) | 8 | 5,305 | 0.4 | 0 | 0.4 | 0.67 | 1.8 |
| mb-bare | 5/5 | 100% | $0.46 (1.06) | 8 | 5,631 | 0.0 | 0 | 0.6 | 0.73 | 0 |

- **Another ceiling, and no cost gap.** Every agent found and fixed every planted bug. MoonBit cost the same as TypeScript (0.96–1.06×). Fixing someone else's MoonBit is no harder than fixing their TypeScript, at this size.
- **Patches, not rewrites.** MoonBit agents changed 7–16 lines of the shipped code on four tasks. `semver` took 43–76 lines. Several fixed everything with `sed` or heredocs, which the `edits` counter doesn't see.
- **The first real stale-syntax error:** a `semver-fix` `mb-bare` agent wrote `try?` (removed in 1.0) in its tests.
  - The compiler said "has been removed" on one of the two lines. On the other it reported only a type mismatch, so the analyzer called that line ordinary.
  - A source rule for `try?` fixed it. That line was added to the classifier's validation set (now 61/61), and all 30 trials were re-analyzed (`scripts/reanalyze.py`).
- **Test strength:** a little lower in MoonBit (0.67–0.73) than TypeScript (0.83). The differences are one or two mutants per task, on one trial per cell, so this is not a finding yet.

### Reading the two pilots together

Over 30 trials, every agent solved every task. MoonBit cost 1.0–1.3× TypeScript, and the guide made no difference. There was no foreign syntax; staleness appeared as API deprecations, one removed construct (`try?`), and the pre-2026 manifest names. On these small single-function tasks the cold-start penalty for MoonBit is close to zero, and the agents' priors carry it. That is 05's "priors are doing the work" row, so 3a can't stand in for Keel-lite. A more informative cold-start test needs a language no model has seen (Keel-lite, or a VeraBench re-run), or larger multi-file tasks.

## Known confounds

| Confound | Handling |
|---|---|
| The TS arm has no type checker (no `tsc` offline; Node only strips types), the MoonBit arms do | As in Experiment C. It makes MoonBit's compile-loop counts look worse and may help its correctness. Report it with the results |
| The model already knows some MoonBit | `mb-bare` measures it. SWE-AGI ([arXiv 2602.09447](https://arxiv.org/abs/2602.09447), vendor preprint) suggests it knows a fair amount |
| The guide targets RC2 and is vendor material | Pinned and stored. Agents can also read core source under `~/.moon`, as they can read Node's own files; the analyzer counts those reads |
| Language-specific traps (above) | Tagged, and reported per tag |
| One model, small single-function tasks | As in 05. Multi-file work and change sequences are stage 1 Experiment A's |

## Files

- `tasks/<task>/`
  - `task.json`
  - `ts/` (generated)
  - `mb/workspace/` (hand-written, except `SPEC.md`)
  - `mb/reference/`
  - `heldout/cases.json` (generated)
- `tasks/<task>-fix/`: generated by `tasks/mutants.py`
- `tasks/port.py`, `tasks/mutants.py`: the generators and the mutant validation
- `templates/`: the prompt and the arms
- `guide/`: the vendor guide, verbatim, with its license
- `scripts/`:
  - per trial: `run-trial.sh`, `make-workspace.sh`, `leak_check.py`, `trial-settings.py`, `oracle.py`
  - grading: `evaluate.py`, `grading.py`, `mb_heldout.py`, `heldout-runner.ts`
  - analysis: `analyze_transcript.py`, `diagnostics.py`, `classify_errors.py`
  - batches and results: `record.py`, `plan.py`, `run-batch.sh`, `summarize.py`, `preflight.sh`, `asleep.py`
- `validation/`: `selftest.py`, `classifier.py`, `dryrun.sh`, `sandbox-smoke.{sh,md}`
- `results/`: appears with the first trial. `runs/` and `smoke/` are gitignored, as in the other experiments
