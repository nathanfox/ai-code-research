# 03: Language Probe (Keel-lite)

- **Status (2027-01-01):** won't be built. The language question is [closed](11-conclusion.md)
- **Purpose:** The smallest language that can answer two questions. How much does it cost agents to write a language they have never seen (L2)? Do Keel's constructs beat their profile equivalents (L3)? It also settles one design question: whether function bodies may use local mutation
- **Not the goal:** a usable language. Keel-lite is a measuring instrument and will be thrown away

---

## What's in and out

The rule: include a construct only if a stage 1 or stage 3 measurement needs it.

| In | Why |
|---|---|
| Functions, `let`, `if`, `match`, `return` | Minimum for real tasks |
| `struct`, `enum` (algebraic data types), exhaustive `match` | docs/06 §2.2. Tests whether agents handle exhaustiveness errors |
| `Result<T, E>` with `?`, and no exceptions | docs/06 §2.2. The profile approximates this with a lint |
| Built-in generic `List`, `Map`, `Option`, `Result` | Enough to write tasks, without implementing user-defined generics |
| `effects { ... }` on functions, checked against what the body calls | Tests L3 for effects against the profile's import lint |
| `requires` / `ensures`, checked at runtime in test builds | Tests L3 for contracts in signatures against the profile's wrapper helper |
| `example` and `property` blocks next to the code | Tests L3 for "the oracle is part of the language" |
| One canonical formatting, enforced by the parser | docs/06 §2.1. Cheap to add, and it measures whether agents fight it |
| Mandatory trailing commas, braces, no significant whitespace | docs/06 §2.1 |
| `var` locals with `while` and `for` loops, **as a variant** | The open design question below. The checker has a values-only mode that rejects them |

| Out | Why |
|---|---|
| User-defined generics, traits, macros, reflection, operator overloading | Large to build, and not needed to measure the penalty. docs/06 excludes macros, reflection and operator overloading anyway |
| SMT verification of `ensures` | Large. Experiment D (Dafny) measures verification separately |
| Async and concurrency | Determinism comes from capabilities in the runtime library, as in the profile |
| Wasm output, package manager, content-hashed dependencies | Not needed to measure agent behavior. Wasm is a stage 4 concern |
| A language server | docs/01 §1.5: the CLI must be enough without one. The probe tests exactly that |

## A sample program

This is what Keel-lite code might look like, following docs/06's syntax. It's a draft. The spec, [spec/keel-lite-v0.md](spec/keel-lite-v0.md), now settles the details. It also fixes one bug in this sample: the property must add `requires n > 0`, or its call to `transfer` violates `transfer`'s own precondition. See [spec/decisions.md](spec/decisions.md#6-property-generators-without-user-defined-generics).

```keel
struct Account {
  id: Int,
  balance: Int,
}

enum TransferError {
  SameAccount,
  InsufficientFunds { needed: Int, available: Int },
}

fn transfer(from: Account, to: Account, amount: Int)
  -> Result<(Account, Account), TransferError>
  requires amount > 0
  ensures match result {
    Ok((a, b)) => a.balance + b.balance == from.balance + to.balance,
    Err(_) => true,
  }
{
  if from.id == to.id {
    return Err(TransferError.SameAccount);
  }
  if from.balance < amount {
    return Err(TransferError.InsufficientFunds { needed: amount, available: from.balance });
  }
  Ok((
    Account { id: from.id, balance: from.balance - amount },
    Account { id: to.id, balance: to.balance + amount },
  ))
}

property transfer_never_creates_money(a: Account, b: Account, n: Int) {
  match transfer(a, b, n) {
    Ok((x, y)) => x.balance + y.balance == a.balance + b.balance,
    Err(_) => true,
  }
}

example transfer(Account { id: 1, balance: 10 }, Account { id: 2, balance: 0 }, 5)
  == Ok((Account { id: 1, balance: 5 }, Account { id: 2, balance: 5 }))

fn record_transfer(log: Path, from: Account, to: Account, amount: Int)
  -> Result<(), IoError>
  effects { fs.append }
{
  fs.append(log, format("{} -> {}: {}\n", from.id, to.id, amount))
}
```

The `keel-ts` profile version of the same code is the comparison point. It would use a `Result` type from the runtime library, `ensures` through a wrapper helper, a fast-check property and a test file, and an effect declared by importing a capability module.

## Design question: local mutation

Keel's semantics are functional: values are immutable, functions are pure by default and effects are declared. That serves the checker. Immutable values keep contracts short, because nothing else can change behind a function's back. Pure functions can be tested, property-checked and replayed in isolation.

What's open is whether the *body* of a function should also be written functionally, with recursion and folds only, or whether it may use mutable locals and loops.

### The two variants

- **Values only.** No reassignment and no loops. Iteration is recursion, or a built-in like `fold`.
- **Local mutation.** `var` declares a local that can be reassigned, and `while` and `for` loops are allowed. Values themselves stay immutable, so reassigning a local only rebinds a name, and nothing can be observed outside the function. A function that uses `var` internally is still pure. Collections follow the same rule: `xs = xs.push(x)` builds a new list rather than changing the old one.

The same function in each variant:

```keel
// Local mutation
fn index_of(xs: List<Int>, target: Int) -> Option<Int>
  ensures match result {
    Some(i) => xs[i] == target && !xs.take(i).contains(target),
    None => !xs.contains(target),
  }
{
  var i = 0;
  while i < xs.len() {
    if xs[i] == target {
      return Some(i);
    }
    i = i + 1;
  }
  None
}

// Values only: same signature and contract, recursive helper
fn index_of(xs: List<Int>, target: Int) -> Option<Int>
  ensures match result {
    Some(i) => xs[i] == target && !xs.take(i).contains(target),
    None => !xs.contains(target),
  }
{
  index_from(xs, target, 0)
}

fn index_from(xs: List<Int>, target: Int, i: Int) -> Option<Int> {
  if i >= xs.len() {
    return None;
  }
  if xs[i] == target {
    return Some(i);
  }
  index_from(xs, target, i + 1)
}
```

The contract is identical in both. Contracts stay functional whichever variant wins; the question is only about bodies.

### What each predicts

- **For local mutation:** most training data is Python, JavaScript and Java, where iteration is a loop. Forcing recursion should cost tokens and errors, and show up as invented syntax (`i += 1`, `xs[i] = ...`, `.push` without rebinding). Runtime contract checks work equally well on loops.
- **For values only:** with no reassignment at all, bodies may be easier to reason about, and contracts may come out stronger because the code is closer to its specification.
- **A practical catch for values only:** Node has no tail-call optimization, so deep recursion overflows the stack. The compiler would have to turn self-recursion into loops, or tasks with large inputs would fail for reasons unrelated to the language.

### Decision rule

Prefer local mutation unless values only gives clearly stronger contracts or fewer held-out bugs at similar cost. "Clearly" means beyond the trial-to-trial spread the pilot shows.

## How it would be built

**Recommendation: write it in TypeScript and compile to TypeScript.**

- **Same runtime as the profile,** so the comparison isolates the language.
- **The test runner is reused.** `property` blocks become fast-check properties, `example` blocks become test cases, and contracts become runtime checks.
- **Small.** Wasm output would mean building a backend before there's evidence the language is worth it.

| Milestone | Contents | Size |
|---|---|---|
| M1. Spec | About 10 pages: grammar, typing rules, effect checking, contracts, test blocks, error codes. Versioned, in two editions: values only and local mutation. This is what agents get in their workspace | S–M |
| M2. Parser and checker | Hand-written recursive-descent parser for an LL(1) grammar, type checker, exhaustiveness and effect checks, canonical-format check, and a values-only mode that rejects `var` and loops | M |
| M3. Compiler and runner | Emit TypeScript, turning self-recursion into loops so values-only code doesn't overflow the stack. `keel test` runs examples, properties and contracts. `keel run` | M |
| M4. Diagnostics | `keel check --json` in the format experiment G chose, with a fix suggestion for common errors | S–M |
| M5. Fixtures | Keel-lite and `keel-ts` versions of every probe task, with held-out tests and answer keys kept away from agents | M |
| M6. Pilot | 3 tasks × 2 arms × 3 repeats | ~$10–20 |

A rough guess is 2,000–4,000 lines of TypeScript for M2–M4. A useful design check: an agent should be able to write most of the compiler from the M1 spec. If the spec isn't clear enough for that, it isn't clear enough for agents writing Keel-lite either.

## Measuring the cold-start penalty

### Arms

| Arm | Language | What the agent gets |
|---|---|---|
| Profile | `keel-ts` | Profile docs, the runtime library, `keel check` and `keel test` |
| Keel-lite | Keel-lite | The spec in the workspace, plus the same tools for Keel-lite |
| Baseline (optional) | Plain strict TypeScript | Normal tooling. Separates the profile's effect from TypeScript's |

### Three sub-experiments

1. **Surface only.** Tasks that use no Keel-specific constructs, just functions, data types and `Result`. Any difference is the pure cost of unfamiliar syntax.
2. **Keel constructs.** Tasks where effects, contracts and properties matter. For example: "add a feature without adding effects to this module", or "this function's contract is violated by some input; find and fix it". This compares each construct with its profile equivalent (L3).
3. **Values only vs. local mutation.** The same tasks in both variants of Keel-lite, each agent given the matching spec edition. Tasks should include some that are naturally loops (searching, accumulating, scanning a buffer) and some that are naturally recursive (trees, parsers). Metrics: cost, invented-syntax rate, contract strength and held-out correctness. See the decision rule above.

### Metrics

| Metric | Why |
|---|---|
| Held-out correctness | The outcome |
| Cost, tokens, API time, turns | Where the dst experiments found the real differences |
| Compile-and-fix loops before first green | A direct cost of unfamiliarity |
| **Invented-syntax rate** | Constructs the agent writes that aren't in the spec (a TypeScript-style `class`, Rust-style `impl`, `try`/`catch`). The most direct measure of the penalty |
| Spec lookups | How often the agent re-reads the spec. It should fall within a session |
| Contract strength | Spec mutation: weaken each `ensures`. A strong contract should then fail a check |

### Tasks

- Use tasks from outside the repo where possible, such as the mini-Git spec from Endoh's benchmark (docs/01 §1.1) or small data-structure tasks. Designing both the language and the tasks invites bias toward the language.
- Include at least one change-request sequence, since docs/01 §1.1 shows costs of types appear early and benefits late.
- Keel-lite has no training-data contamination by construction. That makes it a cleaner measure of the penalty than any existing language.

## Risks to the probe itself

- **Keel-lite is too close to TypeScript,** so the penalty looks small. That is informative, not a flaw: it says familiar syntax works, which docs/06 §5 proposes as the mitigation. The invented-syntax rate shows whether agents are really writing Keel or translating TypeScript.
- **The spec in context is doing all the work.** Measure how much of it the agent reads. A real Keel would also need training data (MultiPL-T, docs/01 §1.4), which this probe can't test.
- **One model.** Like the dst work, results hold for the model tested. Re-running on a second model is cheap once the harness exists.
