# 04: Prior Art

- **Purpose:** What already does parts of Keel, what Keel takes from each, and the "why not just use X?" question each one raises
- **Sources:** the docs in [docs/](../docs/), which cite the originals. This is a summary of the repo's literature sweep (December 2026), not a new one. A fresh sweep is the first task of stage 3, because the field moves monthly

---

## Languages

| Project | What it does that Keel wants | What Keel would add | Why not just use it? |
|---|---|---|---|
| **MoonBit** (docs/01 §1.7, docs/04) | Bills itself as AI-native. Wasm-first, ML-family, ships its own agent. 1.0 reported Nov 2026 | Contracts and properties as syntax, effect rows, oracle lock, assurance levels | **The strongest "why not" for Keel.** If agents do well in MoonBit despite little training data, the cold-start objection weakens for any new language. If they do badly, Keel would struggle too. Stage 3a tests exactly this |
| **Dafny** (docs/02 §3–4) | Contracts as first-class syntax, auto-active SMT verification. Best agent results of the verification languages (82% on vericoding) | A familiar TypeScript/Rust surface, effects, determinism, a test and assurance toolchain, Wasm hosting | Dafny is already the "verified IR" option (docs/06 §4). Experiment D measures whether agents writing Dafny beat agents writing Python with tests. If it wins clearly, Keel's contract design should copy Dafny rather than invent its own |
| **Koka** ([book](https://koka-lang.github.io/koka/doc/book.html), added 2026-12-23, not in the earlier sweep) | Daan Leijen's research language, built around effect types: each function's effects are part of its type, with polymorphic effects and effect handlers. Its book also covers local mutable variables, isolated state and side-effect isolation, the same ground as Keel-lite's local-mutation question | A TypeScript/Rust surface, contracts and properties as syntax, oracle lock, assurance levels, Wasm hosting | Little training data, and its own syntax. It's the model to study for Keel's effect rows and its `var` rule: read its effect-typing and local-variable chapters before writing the Keel-lite spec, rather than reinventing them. Entry based on the book's section structure; details still to be read |
| **Verus** (docs/02) | Verified Rust | A single world for code and specs (Verus's ghost-vs-exec split is a known source of agent failures) | Watch item for L5: if agents get reliably good at Verus, Rust plus Verus covers much of Keel's verification story |
| **Lean 4** (docs/02) | Full theorem proving, where the strongest AI provers are trained | Not a goal. Keel targets everyday code, not mathematics | Out of scope, but its trajectory matters for L5 |
| **Unison** (docs/04) | Definitions identified by hash, which removes dependency drift | Hash-pinned dependencies (docs/06 §2.5) in an ordinary file-based workflow | Tiny training data and a codebase manager instead of files. Keel takes the idea, not the workflow |
| **ll-lang, Synapse** (docs/01 §1.7) | Token-minimal languages "for LLMs" | Keel aims for familiar, not minimal | Hobby projects. Useful mainly as warnings: optimizing for tokens over familiarity fights the training data |

## Ideas and tools

| Source | Idea | Where it lands in Keel | Status in this repo |
|---|---|---|---|
| **Ronacher, "A Language For Agents"** (docs/01 §1.5) | Tooling friction kills agents. No two experiences (with and without a language server). Typed results over exceptions. Explicit effects. No significant whitespace | Design constraints across docs/06 §2 | Practitioner essay, not measured |
| **Type-constrained decoding** (docs/01 §1.2) | Masking tokens so every prefix stays well-typed cut compile errors by about 70% on TypeScript | Prefix-checkable grammar, constrained-decoding server (claim K8) | Deferred: needs decoding control |
| **FoundationDB, TigerBeetle, Antithesis** (docs/03 §2.5, docs/08) | Deterministic simulation as the main way to test distributed systems | Determinism by default, `keel replay` (claim K1) | **Tested:** dst-kv, dst-raft |
| **Meta ACH** (docs/03) | LLM-generated mutants as prompts for test generation | `keel harden` (claim K4) | Untested: Experiment F |
| **ImpossibleBench** (docs/03) | Frontier models edit or special-case tests to pass impossible tasks | Oracle lock, hidden oracle (claim K2) | Untested: Experiment C |
| **MultiPL-T** (docs/01 §1.4) | Test-validated synthetic translation closes the gap for low-resource languages | Stage 4 cold-start plan | Needs training access; out of reach for this repo |
| **Dafny as IR** (docs/02 §3.3) | Agents write Dafny, which compiles to Python that users ship | Alternative architecture (docs/06 §4) | Untested: Experiment D |

## What nobody seems to have built

Based on the sweep so far, no existing project combines all of the following:

- **an oracle the agent can't silently change,** with hashed contracts, properties and tests, and a separate principal needed to change them
- **an assurance level the toolchain computes per function,** from coverage, mutation score, properties and proofs
- **determinism and capability-only I/O as language guarantees,** not conventions
- **a familiar surface,** chosen so training data transfers

Each piece exists somewhere. The bet is that the combination matters more than any one piece. That is what [01-hypotheses.md](01-hypotheses.md) breaks down and what stages 1–3 test.

## Prior-art tasks for stage 3

1. Re-sweep "languages for AI agents" and "AI-native toolchains" for anything since December 2026.
2. Read MoonBit's design material (the interview linked in docs/04) for what its designers found about agents and their language.
3. Check whether any Dafny or Verus tooling already computes something like an assurance level, so Keel can borrow rather than invent it.
4. Read Koka's chapters on effect types, local mutable variables and isolated state, and use them for Keel-lite's `effects` and `var` rules.
