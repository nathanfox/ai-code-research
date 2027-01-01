# 01: What Makes a Language Agent-Friendly?

- **Question:** Is there a language (or set of language properties) that LLM agents perform best in?
- **Short answer:** Today, *training-data abundance* wins on short tasks. But the evidence points to a set of **design properties** that help agents independently of popularity, and some of them conflict.

---

## 1. What the evidence actually says

### 1.1 Popularity beats type safety on small tasks

**Yusuke Endoh's 13-language Claude Code benchmark (2026).** Claude Code (Opus 4.6) implemented a simplified Git in 13 languages, plus type-checked variants of Python and Ruby, so 15 configurations. Each ran 20 times in two phases (600 runs): build from scratch, then extend.

- Ruby, Python, and JavaScript were the **fastest, cheapest, and most stable**.
- Statically typed languages took **1.4–2.6× longer and cost more**. Go was the fastest static language in the table.
- Adding `mypy --strict` to Python made generation ~1.6–1.7× slower.
- **Correctness was almost a non-issue:** only 3 of 600 runs failed (2 Rust, 1 Haskell).
- The author limits the conclusion to *prototyping-scale* work.

Sources: [Endoh on DEV](https://dev.to/mame/which-programming-language-is-best-for-claude-code-508a), [InfoQ coverage](https://infoq.com/news/2026/04/ai-coding-language-benchmark)

**Multi-LCB (2026)** extends LiveCodeBench to 12 languages and finds "weaker results in statically typed or less prevalent languages". ([arXiv 2606.20517](https://arxiv.org/abs/2606.20517))

**Counterpoint on token efficiency.** Dan Luu tested the widely shared claim that dynamically typed languages cost fewer tokens, and ended with "a little more confidence that the claim isn't true". ([pl-tokens](https://danluu.com/pl-tokens/)) The **MirrorCode** benchmark found "little sign of inter-language differences in solve rates". Successful Ada solutions, a language with little training data, used more tokens than average, but the authors call the difference small. ([arXiv 2606.30182](https://arxiv.org/abs/2606.30182)) Luu reads their data differently and sees a correlation between a language's popularity and the quality of the result.

> **Interpretation:** On short tasks the cost of types (more tokens, more compile iterations) shows up right away, while the benefit (fewer regressions as code grows) shows up later, if at all. I found no benchmark of the long-horizon benefit for agents. That gap looked like the most important experiment to run (see [07](07-research-paths-and-experiments.md), Experiment A).

### 1.2 Types help most *inside* the generation loop

**Type-Constrained Code Generation** (Mündler, He, Wang, Sen, Song, Vechev; PLDI 2025) uses prefix automata plus type inference to make sure every partial program the model emits can still be completed into a well-typed one. Their implementation extends to TypeScript. According to the abstract, it "reduces compilation errors by more than half and significantly increases functional correctness".

Sources: [arXiv 2504.09246](https://arxiv.org/abs/2504.09246), [code](https://github.com/eth-sri/type-constrained-code-generation). A follow-up, **TyFlow**, internalizes type reasoning instead of masking tokens ([arXiv 2510.10216](https://www.arxiv.org/pdf/2510.10216)).

**Implication for language design:** a language whose grammar and type system are **cheap to check incrementally, on a prefix**, gives agents something no amount of training data can: guaranteed well-formedness at decode time. Most mainstream languages weren't designed for prefix-checkability (C++ templates, Python's dynamic imports, TypeScript's heavy inference all make it hard).

### 1.3 Compiler feedback works, if errors are actionable

**RustAssistant** (Microsoft Research, 2023) loops an LLM against `rustc`. In the paper's best setting, GPT-4 fixed 93% of small synthetic cases, 72% of Stack Overflow programs and 74% of real GitHub commits. It also fixed Clippy lints at almost 2.4× the rate of Clippy's own autofix. ([arXiv 2308.05177](https://arxiv.org/html/2308.05177v1))

Takeaway: strict compilers are *not* a problem for agents as long as the errors are precise, local, and suggest a fix. Rust's (and Elm's) error-message culture is an asset.

### 1.4 Low-resource languages can be bootstrapped

**MultiPL-T** (Cassano et al., OOPSLA 2024) translates Python training data into Julia, Lua, OCaml, R, and Racket, keeping only translations that pass generated tests. Fine-tuned StarCoderBase-15B did about as well on Lua (31.0%) as the base model did on Python (30.6%). ([arXiv 2308.09895](https://arxiv.org/abs/2308.09895))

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

"We Have a Package for You!" (USENIX Security 2025) tested 16 models. **At least 5.2% of the packages that commercial models suggested, and 21.7% for open models, didn't exist.** When 500 prompts that had produced such a name were run 10 more times, 43% of the made-up names came back every time. That makes "slopsquatting" (registering those names) practical. ([arXiv 2406.10279](https://arxiv.org/abs/2406.10279)) A 2026 follow-up, not peer-reviewed, found rates of 4.6–6.1% for 5 frontier models. ([Socket](https://socket.dev/blog/slopsquatting-targets-across-frontier-llms))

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
