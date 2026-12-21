# 01: What Makes a Language Agent-Friendly?

- **Question:** Is there a language (or set of language properties) that LLM agents perform best in?
- **Short answer:** Today, *training-data abundance* wins on short tasks. But the evidence points to a set of **design properties** that help agents independently of popularity, and some of them conflict.

---

## 1. What the evidence actually says

### 1.1 Popularity beats type safety on small tasks

**Yusuke Endoh's 13-language Claude Code benchmark (2026).** Claude Code (Opus 4.6) implemented a simplified Git in 13 languages, 20 runs each (600 runs), in two phases: build from scratch, then extend.

- Ruby, Python, and JavaScript were the **fastest, cheapest, and most stable**.
- Statically typed languages took **1.4–2.6× longer and cost more**. Go was the best static option.
- Adding `mypy --strict` to Python made generation ~1.6–1.7× slower.
- **Correctness was almost a non-issue:** only 3 of 600 runs failed (2 Rust, 1 Haskell).
- The author limits the conclusion to *prototyping-scale* work.

Sources: [Endoh on DEV](https://dev.to/mame/which-programming-language-is-best-for-claude-code-508a), [InfoQ coverage](https://infoq.com/news/2026/04/ai-coding-language-benchmark)

**Multi-LCB (2025)** extends LiveCodeBench to 12 languages and reports *weaker* results in statically typed or less common languages. ([arXiv 2502.01853](https://arxiv.org/html/2502.01853v2))

**Counterpoint on token efficiency.** A widely shared claim that dynamic languages (e.g., Clojure) are much more token-efficient did not hold up well under scrutiny. The underlying eval found "little sign of inter-language differences in solve rates" and suggested models have learned *generalized* programming skill rather than syntax-matching. Ada, which has little training data, used only ~25% more tokens than average. ([Dan Luu's analysis, via mirror](https://zeli.app/story/49245936.md), [Haskell discourse thread](https://discourse.haskell.org/t/a-first-look-at-token-efficiency/13981))

> **Interpretation:** On short tasks the cost of types (more tokens, more compile iterations) shows up right away, while the benefit (fewer regressions as code grows) shows up later, if at all. Nobody has benchmarked the long-horizon benefit for agents. That gap is the single most important experiment to run (see [07](07-research-paths-and-experiments.md), Experiment A).

### 1.2 Types help most *inside* the generation loop

**Type-Constrained Code Generation** (Mündler, He, Wang, Sen, Song, Vechev; PLDI 2025) uses prefix automata plus type inference to make sure every partial program the model emits can still be completed into a well-typed one. On TypeScript it:

- reduced compilation errors by **~70% on average** (more than half across all models), and
- increased functional correctness by **~16%** (abstract figures, v2).

Sources: [arXiv 2504.09246](https://arxiv.org/abs/2504.09246), [code](https://github.com/eth-sri/type-constrained-code-generation). A follow-up, **TyFlow**, internalizes type reasoning instead of masking tokens ([arXiv 2510.10216](https://www.arxiv.org/pdf/2510.10216)).

**Implication for language design:** a language whose grammar and type system are **cheap to check incrementally, on a prefix**, gives agents something no amount of training data can: guaranteed well-formedness at decode time. Most mainstream languages weren't designed for prefix-checkability (C++ templates, Python's dynamic imports, TypeScript's heavy inference all make it hard).

### 1.3 Compiler feedback works, if errors are actionable

**RustAssistant** (Microsoft Research; ICSE 2025) loops an LLM against `rustc`. GPT-4 fixed ~93% of micro-benchmark errors and ~72% of real-world errors, and fixed Clippy lints ~2.4× better than Clippy's own autofix. ([arXiv 2308.05177](https://arxiv.org/abs/2308.05177))

Takeaway: strict compilers are *not* a problem for agents as long as the errors are precise, local, and suggest a fix. Rust's (and Elm's) error-message culture is an asset.

### 1.4 Low-resource languages can be bootstrapped

**MultiPL-T** (Cassano et al., OOPSLA 2024) translates Python training data into Julia, Lua, OCaml, R, and Racket, keeping only translations that pass generated tests. Fine-tuned Lua performance matched the base model's Python performance. ([arXiv 2308.09895](https://arxiv.org/abs/2308.09895))

This matters for any **new** language. The cold-start problem ("the model has never seen it") can be addressed with test-validated synthetic translation from existing languages. A new language should be designed to make that translation *easy* (familiar semantics, a clear mapping from Python/TS idioms).

### 1.5 Practitioner signal: tooling and stability matter as much as data

Armin Ronacher, ["A Language For Agents" (Feb 2026)](https://lucumr.pocoo.org/2026/2/9/a-language-for-agents/), argues:

- **Tooling friction kills agents** regardless of training data (Swift + Xcode build system).
- **Language churn confuses agents** (Zig: little data *and* changing APIs).
- A language shouldn't have **two experiences** (with-LSP vs. without-LSP). Agents often work without an LSP, so everything must be inferable from source and CLI output.
- **Significant whitespace** is harder for LLMs to edit reliably.
- **Typed results beat exceptions**: agents are "afraid of" exceptions because the error paths aren't visible.
- **Explicit effect markers** make functions easier to test and reason about in isolation.

### 1.6 Supply-chain hallucination is a language-ecosystem problem

USENIX Security 2025 ("We Have a Package for You!"): across 16 models, **~5.2% of package suggestions from commercial models and ~21.7% from open models didn't exist**, and 43% of hallucinated names recurred on every re-run, which makes "slopsquatting" (registering those names) practical. A 2026 follow-up on 5 frontier models found 4.6–6.1% hallucination rates. ([The Register](https://www.theregister.com/2025/04/12/ai_code_suggestions_sabotage_supply_chain/), [Socket follow-up](https://socket.dev/blog/slopsquatting-targets-across-frontier-llms))

**Design implication:** a large standard library, content-addressed dependencies, and a resolver that refuses unknown or unverified packages all remove a whole class of agent errors.

### 1.7 Languages explicitly built "for LLMs"

| Project | Idea | Maturity |
|---|---|---|
| [MoonBit](https://docs.moonbitlang.com/en/latest/language/index.html) | Wasm-first, ML-family; markets itself as "AI-native"; ships an agent (MoonBit Pilot). 1.0 reported Nov 2026 ([Pandaily](https://pandaily.com/idea-moonbit-1-0-programming-language-ai-agents)) | Most serious; industry-backed |
| [Pel](https://arxiv.org/abs/2505.13453v2) | Lisp-like language for *orchestrating* agents, with natural-language conditions | Academic |
| IBM PDL | Declarative YAML prompt-programming | Research/open source |
| [ll-lang](https://dev.to/neftedollar/why-we-built-ll-lang-a-statically-typed-functional-language-for-llms-2hg8), [Synapse](https://dev.to/xzdes/synapse-v10-a-programming-language-for-ai-not-humans-4a2o) | Token-minimal typed functional / S-expression languages | Hobby projects |

Two categories get mixed up here:

- **Languages for agents to write** (MoonBit, ll-lang): general-purpose code an agent produces.
- **Languages for orchestrating agents** (Pel, PDL): glue that calls LLMs.

This repo cares mostly about the first.

---

## 2. Candidate properties of an agent-friendly language

Each property is tagged with how well the evidence supports it.

| Property | Why it helps agents | Evidence |
|---|---|---|
| **Familiar surface syntax** (C/TS/Rust-like) | Uses existing training data; easier synthetic translation | Strong (1.1, 1.4, 1.5) |
| **Prefix-checkable grammar and types** | Enables constrained decoding: no ill-formed output | Strong (1.2) |
| **Precise, local, fix-suggesting errors** | Shorter repair loops | Strong (1.3) |
| **Fast compile/check** (sub-second) | Agents iterate a lot; slow builds multiply cost | Moderate (Endoh's cost data) |
| **Stable language and stdlib** | Training data stays valid | Moderate (1.5) |
| **Errors as values, explicit effects** | Visible control flow; pure functions are easy to test | Practitioner opinion (1.5) |
| **One obvious way to do things** | Less variance between runs; easier review | Opinion; plausible |
| **Contracts/specs as first-class syntax** | Specs become the oracle (see 02) | Strong for Dafny (02) |
| **Batteries-included stdlib, locked dependency resolution** | Fewer hallucinated packages | Strong (1.6) |
| **No significant whitespace** | Robust to diff/patch-style edits | Opinion |
| **Deterministic execution by default** | Reproducible failures; replay (see 03) | Strong in systems testing |
| **Capability-based I/O** | Safe to run agent code; effects are visible | Strong in security (05) |

### Tensions

- **Types vs. tokens and iterations.** Types cost upfront and (probably) pay back later. Gradual typing that agents can *tighten over time* might get both.
- **Familiarity vs. novelty.** Every novel feature (effects, refinement types, proofs) is out of distribution. The trick is novel *semantics* behind a familiar *syntax*.
- **Expressiveness vs. checkability.** Macros, metaprogramming, and reflection make constrained decoding and static analysis harder.

---

## 3. Takeaway

There probably *is* a better language for agents, but it won't win on syntax. It wins by **putting the verification loop inside the language**: prefix-checkable types, built-in contracts, first-class property tests, deterministic execution, and capability-scoped effects, all behind a syntax the models already know. The more practical near-term route may be a **strict profile of an existing language** (e.g., TypeScript or Rust with an agent-oriented linter, effect annotations, and a contract checker) rather than a brand-new one. See [06](06-design-sketch-agent-native-language.md).
