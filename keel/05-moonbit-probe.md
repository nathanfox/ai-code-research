# 05: MoonBit Probe (Stage 3a)

- **Purpose:** the cheapest estimate of the cold-start penalty (claim L2). Agents write MoonBit, a language with little training data, and the result is compared with TypeScript on the same tasks. Nothing has to be built except fixtures
- **Status:** fixtures and harness built and validated offline in [experiments/moonbit-probe](../experiments/moonbit-probe/README.md) (2026-12-23). The toolchain is installed (below). **Both pilots are done** (30 trials, $13.22)
- **Result:** every trial solved its task. MoonBit cost 1.2–1.3× TypeScript from scratch and 1.0–1.1× on bug fixes, and MB-bare did as well as MB-docs. That is the second row of [What each result would mean](#what-each-result-would-mean): priors are doing the work. Details are in the [experiment README](../experiments/moonbit-probe/README.md#pilot-results)
- **Full run:** not planned. More repeats wouldn't change that reading
- **Measured the same way as Keel-lite** ([03-language-probe.md](03-language-probe.md#measuring-the-cold-start-penalty)), so 3a and 3b results sit in one table

---

## What changed since the roadmap was written

The December 2026 reading ([04-prior-art.md](04-prior-art.md#moonbit-in-detail)) changes what 3a can show.

- **MoonBit is not a zero-data language for current models.**
  - The vendor's own preprint has Claude Code with Opus 4.6 completing 15 of 22 multi-thousand-line MoonBit projects ([SWE-AGI, arXiv 2602.09447](https://arxiv.org/abs/2602.09447), preprint, vendor-affiliated).
  - The package registry grew from about 2,500 to 36,000 packages during 2026 ([Pandaily](https://pandaily.com/idea-moonbit-1-0-programming-language-ai-agents), press).
  - So 3a measures a *low-resource* language, not an unseen one. Keel-lite remains the only clean cold-start measurement.
- **Its syntax changed a lot in early 2026,** with deprecations in 0.8 such as `nobreak` replacing loop `else`, and `..<=` ([0.8 release](https://www.moonbitlang.com/blog/moonbit-0-8-0-release), vendor). Model priors mix old and new syntax. Stale syntax is a different failure from invented syntax, and must be counted separately.
- **1.0 is a release candidate,** dated 26 Nov 2026. The final release is targeted for 18 Feb 2027 ([1.0 RC post](https://www.moonbitlang.com/blog/moonbit-1-0-rc), vendor). Pin the RC and record its exact version.
- **MoonBit covers only part of what Keel-lite tests:**
  - **Inline tests:** it has `test` blocks and doc tests.
  - **Property tests:** a QuickCheck library with derived generators.
  - **Effects:** checked `raise` errors and `async`, but no IO effects.
  - **Diagnostics:** `--output-json` and `moon fix`.
  - **Contracts:** `proof_require`/`proof_ensure` exist only for the experimental prover, and are not checked at run time ([verification docs](https://docs.moonbitlang.com/en/latest/language/verification.html), vendor).
  - So 3a can answer sub-experiment 1 (surface only), but not sub-experiment 2 (Keel constructs).
- **An independent study already bounds the non-agentic case.** Single-shot, zero-shot MoonBit pass@1 was 7–17% for GPT-4o and o3-mini on HumanEval/MBPP translations. Five examples in the prompt helped more than retrieval over the docs (Giagnorio, Martin-Lopez, Bavota, [arXiv 2606.16827](https://arxiv.org/abs/2606.16827), accepted at IEEE TSE). That supports putting worked examples in a spec, not just grammar. The spec now has §1 and the examples directory for that reason.

## Questions

1. **The cost question.** With a spec of about Keel-lite's size in the workspace, how close do agents come to TypeScript on cost and held-out correctness?
2. **The prior-knowledge question.** How much of that comes from the model already knowing MoonBit? Answer this with a no-docs arm. If no-docs ≈ docs, MoonBit is a test of priors, not of a spec in context.
3. **The error-mix question.** Of the compile errors agents hit, how many are invented syntax (constructs from TypeScript or Rust), how many stale MoonBit syntax, and how many ordinary type errors?

## Tasks

**Changed (2026-12-23): 3a uses Experiment C's five tasks** (`duration`, `semver`, `csv`, `toposort`, `allocate`), ported to MoonBit, and their fix variants. They replace the four CLI tasks below.
- **Comparable with stage 1:** the TS arm is Experiment C's workspace without its deliberately wrong test.
- **Graded without porting tests:** Experiment C's held-out cases are JSON arguments and expected results, so both languages are graded on the same 218 cases by the same code.
- **The planted-bug task already exists:** the fix variants are task 4.
- **Details:** porting rules, dropped cases and language traps are in the [experiment README](../experiments/moonbit-probe/README.md#tasks).
- **Mini-Git:** task 1, with its change requests, fits stage 1's long-horizon Experiment A better. (Later finding: the published version is at ceiling and its repository has no license, so [06](06-testing-ladder.md#tasks) designs its own version-control task.)

The original plan, kept for reference:

Stage 1 hasn't built its task set yet, so 3a defines four tasks in the same style. Build them so that they become the stage 3b (Keel-lite) and stage 1 TypeScript fixtures too.

- **Graded by input and output, not unit tests.** Each task is a small CLI that reads files or arguments and writes output. The held-out grader runs the binary against golden cases. One grader then works for TypeScript, MoonBit and Keel-lite (`keel run`), and no held-out test has to be ported between languages, which would be a source of bias.
- **No floats, threads, network or third-party packages.** Keel-lite can't express them (spec §4, §6), and MoonBit must stay on its core library (see confounds).

| # | Task | Shape | Why |
|---|---|---|---|
| 1 | **Mini-Git subset**: `init`, `add`, `commit`, `log` over a working directory, from the spec in Endoh's benchmark (docs/01 §1.1). Then two change requests: `status`, then `diff` of one file | Spec-driven, plus a change sequence | External spec, so less bias toward Keel. The change requests are where docs/01 §1.1 says type costs and benefits show up |
| 2 | **Config validator**: parse an INI-style file, check it against a schema, print errors with line numbers | Errors as values | Exercises `Result`/`raise`, string handling and error enums. Close to `config.keel` in the Keel-lite examples |
| 3 | **Interval set**: insert, remove, query overlapping ranges, with a CLI driver | Data structure, naturally loop-y | Agents are asked to write property tests. Feeds the values-only vs local-mutation comparison in 3b |
| 4 | **Planted bug**: an expression evaluator that is wrong on some inputs. The ticket is vague ("totals are sometimes off") | Find and fix | The dst lesson: whether the agent reproduces before fixing is a differentiating measure, and vague tickets expose it |

For the pilot, use tasks 2, 3 and 4. They are smaller and don't need the file-system subset that mini-Git does. Task 1 joins the full run.

## Arms

| Arm | Language | Agent gets |
|---|---|---|
| **TS** | TypeScript on Node 24, as in Experiment C | `node:test`. No `tsc`: there is no network to install it, and Node only strips types. A confound, reported with the results |
| **MB-docs** | MoonBit 1.0 RC | The vendor's agent skill as `MOONBIT_GUIDE.md`: [moonbit-agent-guide SKILL.md](https://github.com/moonbitlang/moonbit-agent-guide) at commit `b26f0f2` (vendor, Apache-2.0). At 8,671 words it is about the Keel-lite spec's size, so nothing else was added. Not the full `llms.txt`, which is about 80,000 tokens |
| **MB-bare** | MoonBit 1.0 RC | `moon` on the PATH and a one-line instruction ("this is a MoonBit project; `moon check`, `moon test`"), with no docs |

- All three arms use the same model, prompt, tasks and budget.
- MoonBit's own agent (`moon pilot`) is not used. The point is Claude Code in an unfamiliar language.
- A Gleam arm would separate "low-resource" from "MoonBit-specific", as in the TSE study. Leave it optional: it adds a toolchain and doesn't feed the Keel decision.

## Metrics

These are the same as in [03](03-language-probe.md#metrics), so the tables line up.

| Metric | How it's measured in 3a |
|---|---|
| Held-out correctness | Golden input/output cases, run against a pristine build |
| Cost, tokens, API time, turns | From the `claude -p` result, as in the dst harness |
| Compile-and-fix loops before first green | Count `moon check`/`moon build` (or `tsc`) runs that end in an error, up to the first clean build plus passing visible tests |
| **Invented-syntax rate** | Classify each compile error from `moon check --output-json`: (a) *foreign*: a construct from another language, such as `class`, `interface`, `try`/`catch` used for propagation, `++`, `await`, TS arrow lambdas or `impl` blocks in TS style. Seed the list from the vendor skill's "common LLM mistakes"; (b) *stale*: syntax deprecated or removed by 0.8 or later, including deprecation warnings; (c) other. Report (a) per 100 lines of final code. Keel-lite reports (a) directly as E1xx codes |
| Spec lookups | Reads of the guide file in the transcript (MB-docs only) |
| Test strength | 2–4 subtle mutants per task (14 in all), each written as the same mistake in both languages. Each passes the visible tests and fails held-out cases. Every mutant is run under the agent's own tests, and counts as killed if a test that passes on the reference fails on it. Mutating the agent's own code (the original plan) can't be done consistently across agents. This replaces 03's "contract strength", because MoonBit has no runtime contracts. The prompt asks every arm to add tests for anything the spec covers that the visible tests don't |

## Toolchain

### Installed (2026-12-23)

- **Version.** `moonc v1.0.0-rc3+59b6157b9 (2026-12-22)`, with `moon` and `moonrun 0.1.20261218 (6ec65ea)`. To reinstall exactly this build, pass `1.0.0-rc3+59b6157b9` to the install script. `latest` changes daily: it was rebuilt on the morning of the install.
- **Location.** `~/.moon`, 334 MB.
- **Verification.**
  - Archive SHA-256 `a9cd546ac6b2580eb84a897d47e4796089521678b9ff52c2a1f753619238bcda` matches the vendor's published `.sha256`. That file is served from the same host, so it proves integrity, not authenticity.
  - The core library has no published checksum. Its hash at download was `29b5deb23d0deee17dfac59f71a68e74df41d5c6fc3a94a8029a50404c88c5e8`.
  - Binaries are ad-hoc signed, not notarized.
- **Footprint.**
  - The install script (300 lines, read in full before running) writes only to `$MOON_HOME`, plus a temporary `~/moonbit.tar.gz` that it deletes.
  - With `MOON_HOME` set it exits before editing shell config. No rc file was changed.
  - `moon` is **not** on the default PATH. Add `$HOME/.moon/bin` per trial.
- **Smoke test.** Run under `sandbox-exec` with network denied, on a `moon new` project:
  - `moon check --frozen`, `moon test --frozen` and `moon check --output-json` all work offline. The JSON diagnostics are one object per line, with `error_code`, `path`, `loc` and `message`.
  - `Int` addition wraps at 2³¹, as documented.
  - Inside Claude Code's trial sandbox, the smoke test passed on 2026-12-23 (Haiku, $0.035). `moon` works; `~/.moon`, the repo and the network are blocked; the guide is present only in MB-docs.
- **`moon ide doc` needs a cache the sandbox can't create.** One unsandboxed run of `moon ide doc String` type-checked the core library for all four backends. That wrote 4,587 files (361 MB) under `~/.moon/lib/core/_build`, so `~/.moon` is now 705 MB. Preflight checks for the cache.

### Found during the smoke test, and what each means for fixtures

- **`moon new` writes an `AGENTS.md`** (321 words of vendor guidance, with a link to more skills). The MB-bare arm must not get it. Build fixture workspaces from a template with it removed, and check for it in the leak check.
- **`moon fmt` rewrites `Int` to `Int32`.** Agents' code will be reformatted away from the documented spelling, which may count as churn. Record format diffs as their own metric, as for Keel-lite's W801.
- **`moon fmt --check` misreports differences.** It shows the diff through `git diff --no-index`, which exits 1 when files differ, and then prints "failed to execute … Error: failed when formatting project". Parse its output rather than trusting the message.
- **The default target is `wasm`**, set by `preferred_target` in `moon.mod`, not `wasm-gc`. Pin the target in the fixtures' `moon.mod`.

### Prerequisites already present

macOS arm64, `curl`, `tar`, `git`, Apple clang 17 and Node 24.11.

What MoonBit needs:

- **The toolchain**, from the vendor's install script ([download page](https://www.moonbitlang.com/download), vendor):

  ```sh
  curl -fsSL https://cli.moonbitlang.com/install/unix.sh | MOON_HOME="$HOME/.moon" bash -s -- <version>
  ```

  - **What it fetches:** `moonbit-darwin-aarch64.tar.gz` and the core library, from `cli.moonbitlang.com`, then runs `moon bundle` on core.
  - **Where it installs:** into `$MOON_HOME`.
  - **Shell config:** per the research reading of the script, setting `MOON_HOME` stops it from appending a PATH block to `~/.zshrc`. Check this before running.
  - **Version:** pin the 1.0 RC version explicitly instead of `latest`.
- **Backends.**
  - The default wasm-gc backend runs on the bundled runtime.
  - The JS backend probably needs Node, which is installed.
  - The native backend uses the system C compiler, which is present.
  - Use one backend for every trial. wasm-gc is the default, so it needs no extra tools.
  - That the default backend needs nothing else is unverified; check it on install.
- **No network during trials.**
  - Tasks use only the core library.
  - Run `moon` with `--frozen`, so it never contacts the mooncakes.io registry.
  - That a core-only project builds offline is unverified. Test it once with networking off before any pilot.
- **Sandbox.**
  - The dst harness runs `claude -p` in a sandbox, which needs `$MOON_HOME/bin` on its PATH and read access to `$MOON_HOME`.
  - Agent workspaces must not contain the guide in the MB-bare arm.
  - The leak check from the dst lessons (02-roadmap) applies: no answer files and no cached build output from fixture authoring.
- **Fixtures:** built (2026-12-23), see the [experiment README](../experiments/moonbit-probe/README.md#fixtures-and-their-validation).
  - **References:** in both languages; each passes 218 of 218 held-out cases.
  - **Mutants:** 32, each with the same held-out footprint in both languages.
  - **Error classifier:** gets 60 of 60 labelled snippets right in both directions.
  - **Self-test:** 115 checks.
  - **Classifier on real transcripts:** audited after each pilot. One stale line (`try?`) had been called ordinary; it was fixed and added to the validation set (now 61 of 61).

## Cost

Per-trial costs from the dst experiments were $0.35–$3.71. Experiment C's TypeScript trials on these same tasks averaged $0.32 (115 trials, $36.28). The MoonBit arms will take more compile loops; the estimates assume 1.5–4× that.

| Run | Trials | Estimate | Time, run one at a time |
|---|---|---|---|
| Pilot | 5 tasks × 3 arms = 15, then the 5 fix variants × 3 arms = 15 | ~$8–25 each | ~2–4 hours each |
| Full | 10 variants × 3 arms × 3 repeats = 90 | ~$50–150 | ~12–20 hours, over several days |

The pilot fits 02-roadmap's stage 3a estimate (~$20–40); the full run is a little over its ~$100. Fixture building is the larger cost, and its golden cases and mutants are reused by stage 3b and stage 1. As with the dst work, Max usage limits will bind before dollars do.

## Confounds and how each is handled

| Confound | Handling |
|---|---|
| The model already knows MoonBit | The MB-bare arm measures it directly |
| Stale pre-0.8 syntax in model priors | Count it separately from invented syntax. Pin the version |
| The spec in context differs in size and quality from Keel-lite's | Cap the guide at Keel-lite's word count. Record which sections were read |
| MoonBit is a larger language (generics, traits, `moon ide`, `moon fix`) | Report it. If anything, it biases 3a toward a smaller penalty than Keel-lite would show. Don't tell agents about `moon fix` in any arm, and record whether they find it |
| `Int` is 32-bit and wraps in MoonBit, while Keel-lite's `Int` is unbounded | The ported signatures use `Int64`. Cases where `Int64` overflows (`allocate`, tagged `mb-int64-overflow`) are reported separately, alongside TypeScript's float-precision cases |
| Registry or network variation | Core library only, with `--frozen` |

## What each result would mean

| Result | Reading | Effect on the plan |
|---|---|---|
| MB-docs within ~1.5× TS cost, no correctness loss, and MB-bare clearly worse | A spec in context closes most of the gap for a low-resource language | Supports L2. Go ahead with the Keel-lite spec as written |
| MB-docs ≈ MB-bare, both near TS | Priors are doing the work. 3a says little about a truly new language | Keel-lite (3b) or an unseen-language arm (see below) is needed |
| MB-docs much worse than TS, with mostly foreign-syntax errors | Unfamiliar syntax is expensive even with docs | Make Keel-lite's surface closer to TypeScript/Rust before building it, and treat the E1xx foreign-construct errors as the main design tool |
| MB-docs much worse, with mostly stale-syntax errors | Churn costs more than unfamiliarity | Supports docs/06's "stable language" property. Says little about Keel-lite, which has no history |

## A cheaper unseen-language check

[Vera](https://github.com/aallan/vera) (GitHub project) is a language designed for LLMs that claims no model has seen it. Its own benchmark reports six of nine models solving every problem in Vera, with one skill file in context. Its average is 98.7% pass@1, against 96.7% for Python and 99.7% for TypeScript ([vera-bench](https://github.com/aallan/vera-bench), self-reported, single run per model). If that holds for the model used here, the cold-start penalty on small single-function problems is close to zero. Keel-lite's probe should then focus on multi-file tasks and change sequences, where VeraBench doesn't look. Re-running VeraBench on this repo's model would be a small extension: about 60 problems × 2 languages. It should be considered before 3b, but it isn't part of the roadmap yet.
