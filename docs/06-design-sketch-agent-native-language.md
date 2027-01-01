# 06: Design Sketch: An Agent-Native Language and Toolchain

- **Purpose:** Combine docs 01–05 into a concrete strawman to critique, prototype, and benchmark.
- **Working name:** *Keel* (placeholder; it keeps the boat upright).
- **Status:** Brainstorm, tested in part. Since 2027-01-01 there is no plan to build the language ([why](../keel/11-conclusion.md)).

---

## 1. Design thesis

> An agent-native language is one where **the cheapest path to "done" is also the correct path**. Every shortcut an agent might take (skipping tests, weakening specs, hiding effects, inventing dependencies, relying on flaky timing) is either impossible or visible.

Three pillars:

1. **Familiar surface, strict core.** TypeScript/Rust-like syntax so existing training data transfers ([01](01-agent-friendly-language-properties.md)), with semantics that are prefix-checkable, effect-tracked, and deterministic.
2. **The oracle is part of the language.** Contracts, properties, and examples are first-class syntax with an assurance ladder the toolchain computes ([02](02-verification-and-provable-correctness.md), [03](03-testing-as-agent-feedback-loop.md)).
3. **Runs anywhere, sandboxed.** Compiles to Wasm components with capability-only I/O ([04](04-runtime-hosting-portability.md), [05](05-new-os-for-agents.md)).

---

## 2. Language features

### 2.1 Syntax
- Braces, no significant whitespace, mandatory trailing commas: robust to patch-style edits.
- **One canonical formatting**, enforced by the parser itself (non-canonical code is a parse warning). Diffs stay minimal and models see one style.
- **No macros, no reflection, no operator overloading** in the core. Expressiveness gives way to checkability. Code generation happens through a separate, explicit, hashed step.
- **Grammar designed for prefix checking**: LL(1)-style, every partial program has a decidable "can still be completed" check. This makes [type-constrained decoding](https://arxiv.org/abs/2504.09246) straightforward.

### 2.2 Types and effects
```keel
fn parse_config(path: Path) -> Result<Config, ConfigError>
  effects { fs.read }
{
  let text = fs.read_to_string(path)?;
  Config.parse(text)
}
```
- Algebraic data types, exhaustive `match`, `Result` for errors (no exceptions; see [Ronacher](https://lucumr.pocoo.org/2026/2/9/a-language-for-agents/)).
- **Effect rows are inferred but must be written on exported functions.** Pure is the default. Effects map 1:1 to Wasm capabilities.
- Local type inference only, with annotations required at module boundaries so the code reads the same with or without an LSP.

### 2.3 Contracts and properties as syntax
```keel
fn sort(xs: List<Int>) -> List<Int>
  ensures result.is_sorted()
  ensures result.is_permutation_of(xs)
{ ... }

property sort_idempotent(xs: List<Int>) {
  sort(sort(xs)) == sort(xs)
}

example sort([3, 1, 2]) == [1, 2, 3]
```
- `requires`/`ensures`/`invariant` are **checked at runtime in test builds** and **sent to an SMT backend** where possible (Dafny-style auto-active verification).
- `property` blocks are run by the built-in PBT engine with type-derived generators and shrinking.
- `example` blocks are unit tests that live next to the code.
- The verifier reports each function's **assurance level** (L0–L6, see [03 §4](03-testing-as-agent-feedback-loop.md)).

### 2.4 Determinism
- No ambient clock, RNG, threads, or network. All of them come in as capabilities.
- The test runtime supplies **virtual time, seeded randomness, and a scheduled-concurrency simulator**, so every test is a deterministic simulation test and every failure replays from a seed.

### 2.5 Dependencies
- Dependencies are referenced by **content hash** (Unison-style) with human-readable aliases in a lockfile.
- The resolver **refuses** packages that are unknown, unsigned, or below a minimum assurance level. Slopsquatting fails closed.
- A large, stable, versioned stdlib reduces the need for dependencies at all.

---

## 3. Toolchain features (the more important half)

| Feature | Behavior |
|---|---|
| `keel check --json` | Machine-readable diagnostics: location, cause, **suggested fix as a patch**, link to the spec clause involved |
| `keel assure` | Computes the assurance level per function; runs coverage, mutation (LLM-filtered equivalent mutants), PBT, and SMT; outputs a single report |
| **Oracle lock** | Contracts, properties, examples, and E2E specs are hashed separately. An agent session can be started with `--oracle=readonly`; changes to oracle files need a separate principal's signature |
| **Hidden oracle** | CI can hold extra properties/tests the agent never sees (held-out set) |
| **Mutation-as-prompt** | `keel harden` emits surviving mutants as prompts ("this mutant survives; add a test or contract that kills it"), à la [Meta ACH](https://arxiv.org/abs/2501.12862) |
| **Spec mutation** | Mutates `ensures` clauses; if the code still verifies with a weaker spec, flags the spec as under-constrained |
| **Constrained-decoding server** | Exposes a "valid next tokens" or "is this prefix completable" API for model integrations |
| **Hash-cached results** | Test and verification results are cached by definition hash; unchanged code is never re-checked |
| **Replay** | `keel replay <seed>` reproduces any failure deterministically, with a structured trace |

---

## 4. Alternative: don't build a language, build a profile

A brand-new language faces the cold-start problem (no training data, no ecosystem). The pragmatic alternative is **"Keel-as-a-profile"** on an existing language:

| Keel feature | TypeScript profile | Rust profile | Python profile |
|---|---|---|---|
| Strict types | `strict` + no `any` lint | native | `mypy --strict` / `pyright strict` |
| Errors as values | lint against `throw`; Result lib | native | lint + Result lib |
| Effects | lint on imports of I/O modules; DI of capabilities | crate-level capability pattern | DI + import lints |
| Contracts | decorator/assert lib + runtime checks | `contracts` crate; **Verus** for proofs | `icontract`, **Nagini** / CrossHair |
| Properties | fast-check | proptest | Hypothesis |
| Mutation | Stryker | cargo-mutants | mutmut / cosmic-ray |
| Determinism | fake timers + seeded RNG | `madsim`/`turmoil` | freezegun + seeded RNG |
| Wasm target | jco / ComponentizeJS | native `wasm32-wasip2/p3` | componentize-py |

**Recommendation:** prototype the *profile* first. It is the fastest way to test whether the features (oracle lock, assurance levels, mutation-as-prompt) actually improve agent outcomes. If they do, and the profile keeps fighting the host language, that's the evidence for a new language.

A third option is the **verified-IR architecture** from [02 §3.3](02-verification-and-provable-correctness.md): agents write Dafny (or a Keel core), which compiles to mainstream TS/Python/Go that humans read and ship.

---

## 5. Risks and counterarguments

- **Out-of-distribution penalty:** every novel construct costs model accuracy until there's training data. Mitigate with MultiPL-T-style synthetic translation ([01 §1.4](01-agent-friendly-language-properties.md)) and very familiar syntax.
- **Models improve faster than languages ship.** By the time a new language matures, models may handle Rust/Lean well enough. The *toolchain ideas* survive this risk better than the *language*.
- **Over-constraining humans.** If humans can't comfortably read or edit the code, adoption fails. Keel should be pleasant for humans too.
- **Spec burden.** If writing contracts is painful, agents will write `ensures true`. The assurance ladder and spec mutation exist to counter this, but it's unproven.
- **SMT brittleness** looks like flakiness to agents. Verification timeouts must be deterministic (resource-limited, not time-limited).
