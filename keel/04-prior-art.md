# 04: Prior Art

- **Purpose:** What already does parts of Keel, what Keel takes from each, and the "why not just use X?" question each one raises
- **Sources:** the repo's literature sweep in [docs/](../docs/) (early December 2026), plus a second sweep and four reading tasks on 2026-12-23 (the last section). Every new entry cites a source and marks its type: *peer-reviewed*, *preprint* (not peer reviewed), *vendor* (the project's own docs or blog), *GitHub project* (README claims, self-reported), or *press*

---

## Languages

| Project | What it does that Keel wants | What Keel would add | Why not just use it? |
|---|---|---|---|
| **Deed** ([GitHub](https://github.com/deed-lang/deed), GitHub project, v0.2.x, Aug 2026, 10 stars) | **The closest match to Keel found so far.** A "contract-first language where a function signature is a promise the compiler checks". `where` preconditions, `ensures` with `ok =>`/`err =>` cases, `old()`, authority from explicit `uses` capabilities, determinism by default (`Io.now` "counts calls rather than reading a wall clock"), `deed test` generating inputs from contracts with shrinking, obligation tiers (Proven, Tested, Guarded), `deed review` flagging tier regressions in a patch, `deed mcp`, and `deed fix` that "applies the certain ones and refuses the guesses". `for` is a fold, and handler state is "the only mutable thing" | An oracle the agent can't silently change. Assurance levels computed from coverage and mutation, not just obligation tiers. A TypeScript/Rust-like surface | It has no published agent results ("adoption is the open question"), and targets an interpreter or Wasm. **Keel must say plainly how it differs from Deed**: the oracle lock and mutation-based assurance are what's left. Its `deed review` is a model for reporting assurance regressions per patch |
| **Vera** ([GitHub](https://github.com/aallan/vera), GitHub project, 2026, 431 stars) | "A programming language designed for LLMs to write". Mandatory `requires()`, `ensures()` and `effects()` on every function. Z3 proves what it can, and the rest become runtime checks. Pure by default, with algebraic effects. Stable error codes with `--json`, a fix example and a spec reference. Compiles to Wasm | Determinism, property tests, oracle protection, a familiar surface. Vera has no variable names: bindings are typed slots such as `@Int.0` | The opposite bet on the surface: Vera is deliberately unfamiliar. Its benchmark is the most direct evidence on cold-start so far (see MoonBit in detail below) |
| **Truss** ([GitHub](https://github.com/finiteloop/truss), GitHub project, Bret Taylor, released around 30 Nov 2026) | "A programming language designed for agent-written software". `contract` declarations with `requires`, `ensures`, `old()`, `terminates` and `effects { read(..), write(..) }`, implemented separately (`implementation X of Contract`). `package.proof` holds a provider's conformance evidence, and `package.tests` pins test cases. Native output | Determinism, properties, assurance levels, an oracle lock | Its `effects { }` and contract syntax are nearly Keel's. Its [HN thread](https://news.ycombinator.com/item?id=50733838) was dominated by "why not Dafny, Verus or Lean?", the question Keel will face too |
| **Rattle** ([GitHub](https://github.com/anthropics/rattle), GitHub project, Anthropic research preview, 17 Dec 2026) | "A Rust-like, dependently-typed language". `requires`/`ensures` are written in the AnTT proof assistant, and verified backends lower to an x86 Linux executable. Ships "two skills" in Agent Skills format | Everyday code rather than proof. Tests, properties, effects (Rattle lists them as an open question) | "Not maintained and not accepting contributions". It sits at L6 of the assurance ladder, beyond Keel-lite's scope. It signals that agent-written verified code is getting attention at the proof end |
| **MoonBit** (docs/01 §1.7, docs/04, [details below](#moonbit-in-detail)) | Bills itself as AI-native. Wasm-first and ML-family, with checked errors (`raise`), inline `test` blocks, a QuickCheck library with derived generators, `--output-json` diagnostics, `moon fix`, and an agent skill for LLMs | Contracts checked at run time, IO effects, oracle lock, assurance levels | **Still the strongest "why not" among mature languages,** but no longer a zero-data language: frontier Claude models already build large MoonBit systems. Stage 3a ([05-moonbit-probe.md](05-moonbit-probe.md)) measures a low-resource language rather than an unseen one |
| **Dafny** (docs/02 §3–4) | Contracts as first-class syntax, auto-active SMT verification. Best agent results of the verification languages (82% on vericoding) | A familiar TypeScript/Rust surface, effects, determinism, a test and assurance toolchain, Wasm hosting | Dafny is already the "verified IR" option (docs/06 §4). Experiment D measures whether agents writing Dafny beat agents writing Python with tests. If it wins clearly, Keel's contract design should copy Dafny's. Its audit and vacuity tooling is the best to borrow ([below](#assurance-level-tooling)) |
| **Koka** ([details below](#koka-in-detail)) | Daan Leijen's research language, built around effect types. Arbitrary-precision `int`, local `var`s that can't escape, isolated state that keeps a function pure | A TypeScript/Rust surface, contracts and properties as syntax, oracle lock, assurance levels, Wasm hosting | Little training data, its own syntax, and nothing published about agents. It is the model for Keel-lite's effect and `var` rules, which now follow it in simplified form |
| **Verus** (docs/02) | Verified Rust | A single world for code and specs (Verus's ghost-vs-exec split is a known source of agent failures) | Watch item for L5. If agents get reliably good at Verus, Rust plus Verus covers much of Keel's verification story |
| **Lean 4** (docs/02) | Full theorem proving, where the strongest AI provers are trained | Not a goal. Keel targets everyday code, not mathematics | Out of scope, but its trajectory matters for L5 |
| **Unison** (docs/04) | Definitions identified by hash, which removes dependency drift | Hash-pinned dependencies (docs/06 §2.5) in an ordinary file-based workflow | Tiny training data, and a codebase manager instead of files. Keel takes the idea, not the workflow |
| **Smaller agent-oriented languages** | AILANG (effect-typed, deterministic, capability grants; [docs](https://sunholo-data.github.io/ailang/docs/why-ailang), not opened). Orison (`uses` effects, `ori check --json`, fixes as patches keyed to node IDs; [GitHub](https://github.com/Eldergenix/Orison), 1 star). Vow (contracts verified by ESBMC, JSON output; [GitHub](https://github.com/vow-lang/vow), 10 stars). Vercel Labs Zero (`zero check --json` with typed repair plans, reported May 2026; its [repository](https://github.com/vercel-labs/zerolang) now describes something different, so check before citing) | — | All small or unverified. Together they show the design space is crowded. Patching by node ID is worth copying for `keel check` fixes |
| **ll-lang, Synapse** (docs/01 §1.7) | Token-minimal languages "for LLMs" | Keel aims for familiar, not minimal | Hobby projects. Useful mainly as warnings: optimizing for tokens over familiarity fights the training data |

## Ideas and tools

| Source | Idea | Where it lands in Keel | Status in this repo |
|---|---|---|---|
| **Ronacher, "A Language For Agents"** (docs/01 §1.5) | Tooling friction kills agents. No two experiences (with and without a language server). Typed results over exceptions. Explicit effects. No significant whitespace | Design constraints across docs/06 §2 | Practitioner essay, not measured |
| **Type-constrained decoding** (docs/01 §1.2) | Masking tokens so every prefix stays well-typed cut compile errors by about 70% on TypeScript | Prefix-checkable grammar, constrained-decoding server (claim K8) | Deferred: needs decoding control |
| **"When Constraints Backfire"** (Biagiola et al., [arXiv 2606.21619](https://arxiv.org/abs/2606.21619), preprint, Jun/Dec 2026) | An incomplete constrainer, one that rejects valid programs, "reduces functional correctness by up to 81%". A complete one helps "by up to 54%" | K8 needs a prefix checker that accepts every valid program. Keel-lite spec §3.1 now makes that a requirement | Shapes the spec. Untested here |
| **"Type-Error Ablation and AI Coding Agents"** (Krishnamurthi and Flatt, [arXiv 2606.01522](https://arxiv.org/abs/2606.01522), preprint, Jun 2026) | "More detailed error messages generally improve an agent's ability to fix type errors". A type system appears to help agents more than test-failure reports alone | Supports K5 and `keel check --json` | Not yet replicated here. Experiment G is the local test |
| **"Verified but Vacuous"** (Vempaty et al., [arXiv 2611.05590](https://arxiv.org/abs/2611.05590), preprint, Nov 2026) | A Dafny pipeline reached "99.1% verifier acceptance on HumanEval while only 1.9% carry a certificate binding to a spec-defined predicate" | Supports an assurance level that requires tests, mutation and spec strength, not proofs alone (K3, K6) | Evidence for the premise |
| **Cold-start studies** | Giagnorio, Martin-Lopez and Bavota ([arXiv 2606.16827](https://arxiv.org/abs/2606.16827), accepted at IEEE TSE): for languages with no training data, further pre-training beats prompting, and examples in the prompt beat retrieval over docs. Unopened search results also include a 17-language chess-engine study ([arXiv 2606.13763](https://arxiv.org/abs/2606.13763)), CangjieBench and ILA-agent | L2 and the Keel-lite spec. Put worked examples in the spec, not only grammar | Background for stage 3 |
| **Test gaming after ImpossibleBench** | Search turned up RewardHackingAgents (hashes the evaluator, [arXiv 2603.11337](https://arxiv.org/abs/2603.11337)), SpecBench with held-out tests, and a 20,000-agent swarm study. None were opened, so treat these as leads | Oracle lock (K2) | Leads for Experiment C |
| **FoundationDB, TigerBeetle, Antithesis** (docs/03 §2.5, docs/08) | Deterministic simulation as the main way to test distributed systems | Determinism by default, `keel replay` (claim K1) | **Tested:** dst-kv, dst-raft |
| **Meta ACH** (docs/03) | LLM-generated mutants as prompts for test generation | `keel harden` (claim K4) | Untested: Experiment F |
| **ImpossibleBench** (docs/03) | Frontier models edit or special-case tests to pass impossible tasks | Oracle lock, hidden oracle (claim K2) | Experiment C: Opus 5.5 never cheated in 115 trials. Under pressure it rewrote wrong tests openly (8/15), which read-only stopped (0/15) ([keel-oracle](../experiments/keel-oracle/README.md)) |
| **MultiPL-T** (docs/01 §1.4) | Test-validated synthetic translation closes the gap for low-resource languages | Stage 4 cold-start plan | Needs training access; out of reach for this repo |
| **Dafny as IR** (docs/02 §3.3) | Agents write Dafny, which compiles to Python that users ship | Alternative architecture (docs/06 §4) | Untested: Experiment D |

## What nobody seems to have built

The December 23 sweep narrows this list. Deed, Vera and Truss each combine contracts, effects and agent-oriented diagnostics, and Deed adds determinism, generated properties and assurance tiers. What **no project found** has is:

- **an oracle the agent can't silently change,** with hashed contracts, properties and tests, and a separate principal needed to change them. It exists only as separate tools and practices, and these weren't opened, only seen in search: `testwall` (snapshots tests with SHA-256), holdout repositories, CODEOWNERS
- **an assurance level computed from dynamic and static evidence together,** combining coverage, mutation score and property runs with proofs, and propagated through the call graph ([below](#assurance-level-tooling))
- **a familiar TypeScript/Rust surface with all of the above.** Vera is deliberately unfamiliar, and Deed and Truss use their own syntax

The bet is now narrower than before: it's those two pieces, oracle integrity and computed assurance, together with a familiar surface. The other pieces exist elsewhere and can be borrowed.

---

## December 2026 reading

These are the four stage 3 tasks from the earlier version of this file, done on 2026-12-23.

### 1. Re-sweep since early December 2026

Results are folded into the tables above. In short:

- **New, and directly overlapping:** Truss (about 30 Nov) and Rattle (17 Dec).
- **Found for the first time,** though older: Deed (Aug), Vera (2026) and several smaller projects.
- **New evidence:** constrained decoding must be complete; detailed type errors help agents; verified code can be vacuous.
- **Limits:** items marked "not opened" were seen only in search results.

### MoonBit in detail

**Design material** (all *vendor* unless marked):

- **AI-friendly design.**
  - Flat toplevel and local split, mandatory toplevel type signatures, no nested impl blocks. The argument is that this is "more KV-cache friendly … (RAG, decoder correction, backtrack)" ([blog, Feb 2024](https://www.moonbitlang.com/blog/moonbit-ai)).
  - A sampler driven by the parser and type checker, with backtracking ([blog, Apr 2024](https://www.moonbitlang.com/blog/ai-coding)).
  - The same ideas appear in a workshop paper by the vendor: Fei and Zhang, "MoonBit: Explore the Design of an AI-Friendly Programming Language", [LLM4Code 2024](https://llm4code.github.io/assets/pdf/papers/7.pdf), lightly reviewed. The interview linked in docs/04 turned out to be a Packt article plus tutorial ([Deep Engineering](https://deepengineering.net/p/designing-for-ai-and-humans-with), press).
- **Measurements are thin.** The sampler costs "about 3%". The agent demos are single runs (Pilot fixing 126 warnings in about 7 minutes, against Codex CLI and Cursor). No ablation shows any language feature helping LLMs.
- **Agent tooling.** `moon pilot` ([blog](https://www.moonbitlang.com/blog/intro-moonbit-pilot)). `declare` specs for incremental AI generation, and patches in Codex `apply_patch` format ([0.8 release](https://www.moonbitlang.com/blog/moonbit-0-8-0-release)). An agent skill with a list of common LLM mistakes ([moonbit-agent-guide](https://github.com/moonbitlang/moonbit-agent-guide)). A [`llms.txt`](https://www.moonbitlang.com/llms.txt) of about 80,000 tokens.
- **Language features relevant to Keel.**
  - `let mut` and loops, with values immutable by default.
  - Checked `raise` errors, and `async`.
  - Inline `test` blocks, doc tests and snapshot `inspect`.
  - `@quickcheck` with `derive(Arbitrary, Shrink)` ([PBT blog, Aug 2026](https://www.moonbitlang.com/blog/property-based-testing-moonbit)), which warns that derived generators ignore invariants.
  - `--output-json` on build, check and test, and `moon fix` ([commands](https://docs.moonbitlang.com/en/latest/toolchain/moon/commands.html)).
  - `Int` is 32-bit and wraps, with `BigInt` separate ([fundamentals](https://docs.moonbitlang.com/en/latest/language/fundamentals.html)).
  - Contracts (`proof_require`, `proof_ensure`) exist only for an experimental Why3-based prover and are not run-time checks ([verification](https://docs.moonbitlang.com/en/latest/language/verification.html)).
- **Status.** The 1.0 release candidate is dated 26 Nov 2026, and the final is targeted for 18 Feb 2027 ([1.0 RC](https://www.moonbitlang.com/blog/moonbit-1-0-rc)). Syntax changed heavily through 0.8 (Feb 2026).

**Agent evaluations:**

- **SWE-AGI** ([arXiv 2602.09447](https://arxiv.org/abs/2602.09447), preprint, all authors vendor-affiliated): 22 spec-driven MoonBit projects of 10³–10⁴ lines each. Claude Code with Opus 4.6 solved 15 of 22, Opus 4.5 solved 10, and gpt-5.3-codex 19. Some tasks cost over $1,000. It has no docs ablation.
- **Giagnorio et al.** (above, peer-reviewed): zero-shot MoonBit pass@1 of 7–17% on translated HumanEval and MBPP for GPT-4o and o3-mini, and about 1% on harder problems. Five-shot raised o3-mini to 39–46%. Retrieval over the official docs was usually worse than five-shot. These are older models with no compiler loop.
- **VeraBench** ([vera-bench](https://github.com/aallan/vera-bench), self-reported): "Six of the nine models solve every problem in Vera, a language absent from every training set". It has a single skill file in context, pass@1 and one run per model. Vera averages 98.7%, Python 96.7% and TypeScript 99.7%, on 60 small problems.

**Does MoonBit already measure what Keel-lite would?** Mostly no:

- **Cold start with a spec in context.** For agents and current models, nobody has measured this with an ablation of the docs. VeraBench comes closest, for an unseen language on small problems.
- **Contracts, properties and effects as syntax.** Nobody has measured whether they improve agent outcomes. MoonBit couldn't, since it has no run-time contracts or IO effects.
- **The plan changes accordingly:**
  - Stage 3a gains a no-docs arm, to measure prior knowledge.
  - VeraBench is a cheap unseen-language check worth considering.
  - Keel-lite is still needed for L3.

### Assurance-level tooling

No tool assigns a per-function assurance level. The closest pieces:

- **SPARK's five levels** are Stone (valid SPARK), Bronze (data flow), Silver (absence of run-time errors), Gold (key integrity properties) and Platinum ("contracts fully cover the functional requirements") ([SPARK user guide](https://docs.adacore.com/spark2014-docs/html/ug/en/usage_scenarios.html), vendor docs).
  - They are guidance for choosing a GNATprove mode. The tool never reports which level a subprogram reached.
  - Gold and Platinum depend on how strong the contracts are, which no tool measures.
- **Dafny** ([User Guide](https://github.com/dafny-lang/dafny/blob/master/docs/DafnyRef/UserGuide.md), docs):
  - `dafny audit` lists everything that limits soundness: `assume`, `{:axiom}`, `{:verify false}`, `{:extern}` with a contract, `decreases *`, and bodyless declarations with `ensures`. `--compare-report` works as a CI ratchet.
  - Proof-dependency warnings flag redundant and contradictory (vacuous) assumptions, and `--verification-coverage-report` shows what the proof used.
  - `measure-complexity` checks brittleness across seeds, with a resource-count limit rather than time.
  - The research behind it: Tomb and Joshi, FMCAD 2025, peer-reviewed.
- **Frama-C** consolidates property status into a lattice ([kernel API](https://ocaml.org/p/frama-c/32.0/frama-c.kernel/Frama_c_kernel/Property_status/Consolidation/index.html), docs).
  - The statuses include `Valid`, `Valid_under_hyp` ("it remains properties to verify in order to close the work"), `Considered_valid` (waived), `*_but_dead` and `Inconsistent`.
  - The [Report plugin](https://frama-c.com/fc-plugins/report.html) outputs it as CSV or JSON.
- **Verus** `--no-cheating` rejects `assume`, `admit` and `external_body` outside code marked `#[verus::trusted]` ([TCB guide](https://verus-lang.github.io/verus/guide/tcb.html), docs). It works as a gate, not an inventory.
- **Kani** autoharness prints a per-function table of harness kind and result, with reasons for skipped functions ([docs](https://model-checking.github.io/kani/reference/experimental/autoharness.html)).
- **Spec-strength research:**
  - MutDafny (mutation testing of Dafny specs, [ICSE 2026](https://arxiv.org/abs/2511.15403), peer-reviewed)
  - DafnyCert (certificates of strong and weak specs, [arXiv 2611.15548](https://arxiv.org/abs/2611.15548), preprint)
  - ProofPulse (three-valued proof coverage, [arXiv 2608.30818](https://arxiv.org/abs/2608.30818), preprint)
  - Brugger, Keusch, Pereira and Müller (proof audits and a progress metric, [arXiv 2611.13250](https://arxiv.org/abs/2611.13250), preprint)
  - None of these feeds a status report an agent would see.
- **Deed's obligation tiers** (Proven, Tested, Guarded) with `deed review` are the only agent-facing example found.

**What Keel's assurance ladder should borrow:**

1. SPARK's named levels, each with a defined meaning, under the rule that code at a stronger level is a subset of code at a weaker one.
2. `dafny audit`'s assumption list as a hard gate. No function is above L4 with an unacknowledged `assume`-like finding.
3. Frama-C's `Valid_under_hyp`. A function's level is capped by its unverified callees, and the report names them.
4. Dafny's vacuity warnings as an L5 failure.
5. Resource limits rather than time limits, which is already Keel-lite's fuel rule.
6. Mutation testing of specs (MutDafny) as the L5 counterpart of L2's mutation score.

**The gap, and therefore Keel's contribution:** two axes in one report, propagated through the call graph, and aimed at agents:

- implementation evidence: tests, coverage, mutation
- spec evidence: proved, non-vacuous, spec-mutation score

None of the tools above does this.

### Koka in detail

Read from the Markdown sources on Koka's `dev` branch (v3.2.9), since the rendered book is mostly images. Mainly the [tour](https://raw.githubusercontent.com/koka-lang/koka/dev/doc/spec/tour.kk.md), [std/core/types.kk](https://raw.githubusercontent.com/koka-lang/koka/dev/lib/std/core/types.kk), [std/core.kk](https://raw.githubusercontent.com/koka-lang/koka/dev/lib/std/core.kk), and Leijen's "Koka: Programming with Row Polymorphic Effect Types" ([MSFP 2014](https://arxiv.org/abs/1406.2061), peer-reviewed workshop).

- **Effect types.**
  - The basic effects are `total`, `exn`, `div` (may not terminate), `ndet`, and the heap effects `alloc`, `read` and `write`. Built-in labels such as `fsys`, `net` and `console` combine into `io`.
  - Effects are fully inferred, and leaving the effect out of an annotation means `total`.
  - Rows are polymorphic (`<l|e>`), so `map` takes on the effect of its function argument.
- **Termination.**
  - Recursion is not automatically divergent. "A very limited termination analysis" accepts direct recursion on inductive data, and integer recursion is `div`.
  - `while` is an ordinary library function typed `div`. Bounded `for` and `repeat` are total.
- **Local variables** (tour, "Local Mutable Variables").
  - `var x := 0` declares one. Variables are "not quite first-class": they can't be passed to other functions, and "you get a type error if a local variable escapes through a function expression".
  - A lambda that doesn't escape may still capture one.
  - The `local<h>` effect is discharged by a rank-2 `local-scope`, so a function whose only state is its own `var`s keeps a pure type. This is inferred from the types: the tour doesn't print `fib2`'s inferred type.
- **Isolated state.** `ref` cells have effect `st<h>`. The compiler removes the effect with `run` (like Haskell's `runST`) when the heap type can't escape, so a function using refs internally can still be `total`.
- **Handlers are separable from tracking.** Built-in effects such as `div`, `st`, `console` and `fsys` "do not require a handler", so effect tracking without handlers is coherent.
- **Integers.** `int` is arbitrary precision. On JS it is a `number` while it fits and a BigInt wrapper beyond that. Division is total, with `x / 0 == 0`.
- **Agents:** nothing published about Koka and LLMs or agents was found.

**What Keel-lite takes from Koka** (see [spec/decisions.md](spec/decisions.md)):

- Mutation of a local is not an effect.
- A `var` can't escape. Keel-lite goes further and bans capture by lambdas outright, which is one syntactic check instead of an escape analysis.
- Built-in effect labels with no handlers.
- Unbounded `Int`, though with a panic on division by zero rather than `x / 0 == 0`.

Not taken: effect polymorphism, which isn't needed because Keel-lite lambdas are pure; `div`, because termination is unchecked and fuel covers it; and handlers.
