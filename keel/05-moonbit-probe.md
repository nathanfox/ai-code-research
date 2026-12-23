# 05: MoonBit Probe (Stage 3a)

- **Purpose:** the cheapest estimate of the cold-start penalty (claim L2). Agents write MoonBit, a language with little training data, and the result is compared with TypeScript on the same tasks. Nothing has to be built except fixtures
- **Status:** plan only. Nothing is installed, and no trials have run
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
| **TS** | Strict TypeScript, or `keel-ts` if stage 1 has built it by then | Normal tooling: `tsc`, a test runner, fast-check |
| **MB-docs** | MoonBit 1.0 RC | A MoonBit language guide in the workspace, capped at about the Keel-lite spec's size (≈8,500 words). Use the vendor's agent skill ([moonbit-agent-guide SKILL.md](https://github.com/moonbitlang/moonbit-agent-guide), vendor, about 6,000 words) plus the testing and quickcheck pages if they fit. Not the full `llms.txt`, which is about 80,000 tokens |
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
| Test strength | Five hand-planted mutants per task, applied to the agent's final code. Count how many the agent's own tests kill. This replaces 03's "contract strength", because MoonBit has no runtime contracts. Run the same measure on the TS and Keel-lite arms |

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
  - Not yet tested: inside Claude Code's trial sandbox (`trial-settings.py`).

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
- **Fixtures** (S–M):
  - a reference solution per task in TypeScript and MoonBit, used only to validate the golden cases
  - the golden cases themselves
  - the five planted mutants per task
  - an error classifier for `moon check --output-json`
  - The classifier must be validated in both directions against real transcripts, as the dst analyzer was.

## Cost

Per-trial costs from the dst experiments were $0.35–$3.71. Tasks here are smaller than the Raft bugs, but the MoonBit arms will take more compile loops.

| Run | Trials | Estimate | Time, run one at a time |
|---|---|---|---|
| Pilot | 3 tasks × 3 arms × 2 repeats = 18 | ~$15–35 | ~3–5 hours |
| Full | 4 tasks × 3 arms × 5 repeats = 60 | ~$60–120 | ~10–15 hours, over several days |

The pilot fits 02-roadmap's stage 3a estimate (~$20–40); the full run is a little over its ~$100. Fixture building is the larger cost, and its golden cases and mutants are reused by stage 3b and stage 1. As with the dst work, Max usage limits will bind before dollars do.

## Confounds and how each is handled

| Confound | Handling |
|---|---|
| The model already knows MoonBit | The MB-bare arm measures it directly |
| Stale pre-0.8 syntax in model priors | Count it separately from invented syntax. Pin the version |
| The spec in context differs in size and quality from Keel-lite's | Cap the guide at Keel-lite's word count. Record which sections were read |
| MoonBit is a larger language (generics, traits, `moon ide`, `moon fix`) | Report it. If anything, it biases 3a toward a smaller penalty than Keel-lite would show. Don't tell agents about `moon fix` in any arm, and record whether they find it |
| `Int` is 32-bit and wraps in MoonBit, while Keel-lite's `Int` is unbounded | Keep golden cases within 32-bit range. Add one overflow-adjacent case per task, and report it separately |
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
