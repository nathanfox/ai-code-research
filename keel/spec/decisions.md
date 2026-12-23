# Keel-lite v0: Design Decisions

- **Purpose:** the choices [keel-lite-v0.md](keel-lite-v0.md) makes, each with a recommendation and a one-line rationale, plus where the spec departs from [docs/06](../../docs/06-design-sketch-agent-native-language.md) and [03-language-probe.md](../03-language-probe.md)
- **Test applied to every choice:** does it help agents write correct code, and does it keep the checker simple? Expressiveness counts only if a probe task needs it
- **Status:** proposals. Each is reflected in the spec draft, so changing one means editing the spec

---

## The six decisions

### 1. How effects reach code

**Recommendation: ambient namespaced operations (`fs.append(...)`) checked against the function's `effects { }` clause. No capability parameters.**

Rationale: it keeps docs/06's syntax and makes checking a subset test. Capability parameters are what the TypeScript profile already does (dependency injection), so they would measure nothing new.

- **Agents:**
  - Calling `fs.read_to_string(path)` looks like every standard library they know.
  - Threading a capability value through each call chain is extra code to get wrong, and agents tend to drop it in refactors.
  - The effects still show up in every signature, which is what K7 and L3 care about.
- **Checker:** each call contributes one label, or a callee's declared set. The check is Δ ⊇ used (E501, E502), with no effect variables or inference.
- **Determinism:** the runtime binds the names. `keel test` swaps in a simulated file system, clock and RNG (spec §6.3), which is what a capability parameter would have bought.
- **Rule of thumb:** effects are **declared on every function that has them, never inferred.** docs/06 infers them except on exported functions, but Keel-lite has no modules or exports, and a signature that reads the same with or without tools is Ronacher's point (docs/01 §1.5).
- **Prior art:**
  - Koka shows that built-in labels like `fsys`, `console` and `net`, with no handlers, are a coherent effect system ([Koka std/core/types.kk](https://raw.githubusercontent.com/koka-lang/koka/dev/lib/std/core/types.kk), comment on `handled`).
  - Vera and Truss both put a mandatory `effects` clause in the signature ([Vera](https://github.com/aallan/vera), [Truss](https://github.com/finiteloop/truss); both GitHub projects).
  - Deed instead uses explicit capabilities, written as a `uses` list ([Deed](https://github.com/deed-lang/deed), GitHub project). If Keel-lite's effects arm loses to the profile, Deed's choice is the alternative to try.

### 2. Function values and lambdas

**Recommendation: lambdas (`|acc, x| acc + x`) and named functions only as arguments to built-in higher-order methods (`map`, `filter`, `fold`, `any`, `all`, `find`, `sort_by`, `map_err`). There are no function types, so function values can't be stored, passed to user functions or returned (E119, E120). Lambdas are pure (E503), and in the local-mutation edition they can't mention a `var` (E707).**

Rationale: agents reach for `map`, `filter` and `fold` constantly, and values only can't do without `fold`. Restricting where lambdas go means the checker always knows their parameter types and needs neither effect polymorphism nor closures in data.

- **Agents:** `|x| ...` is Rust's syntax and is LL(1). TypeScript's `(x) => ...` is not, because `(` also starts a tuple, so it gets a precise foreign-construct error with a fix (E110). Making lambdas pure means a lambda never hides an effect, and the effect clause stays complete.
- **Checker:** lambdas are only ever *checked* against a built-in's signature, never inferred. That removes the hardest part of local inference.
- **Why ban capturing a `var` rather than copy Koka:**
  - Koka lets a non-escaping lambda capture a local `var` and uses a rank-2 scope to stop it escaping ([Koka tour, "Local Mutable Variables"](https://raw.githubusercontent.com/koka-lang/koka/dev/doc/spec/tour.kk.md)).
  - An outright ban is one syntactic check with an obvious fix: copy it into a `let`.
  - Since lambdas can't escape anyway, the ban loses almost nothing.
- **Cost:** effectful iteration needs a loop or recursion, not `map`. That is a deliberate nudge: effects stay at the edges.

### 3. Integers on a JavaScript runtime

**Recommendation: `Int` is arbitrary precision, compiled to `bigint`. It never overflows. `/` truncates toward zero, and division by zero panics (P003).**

Rationale: one integer type with mathematical semantics means agents can't write overflow bugs, and generated large values (§8.3) never fail for reasons unrelated to the task. It also matches what an SMT backend would assume later.

- **Rejected: `number`.** It silently loses precision above 2⁵³ and has no integer division. Every property test with large integers would turn up float artefacts.
- **Rejected: 64-bit with an overflow panic.** It is safer than wrapping, but it adds a failure mode that probe tasks never need, and it makes contracts like `a + b == c` partial.
- **Prior art:**
  - Koka's `int` is arbitrary precision. On JS it uses a hybrid of `number` and BigInt for speed ([Koka std/core/int.kk](https://raw.githubusercontent.com/koka-lang/koka/dev/lib/std/core/int.kk), [inline/types.js](https://raw.githubusercontent.com/koka-lang/koka/dev/lib/std/core/inline/types.js)).
  - Plain `bigint` is simpler, and probe workloads are small. Switch to the hybrid only if a task is too slow.
  - Koka makes `x / 0 == 0` total. Keel-lite panics instead, because a silent zero is the kind of surprise that produces held-out bugs.
- **No `Float`** in v0. Tasks must not need it. Add it only if a probe task does.

### 4. Equality and string formatting

**Recommendation: structural `==` on every type, with no reference identity. Display is the literal syntax that would construct the value. `format("{} -> {}", a, b)` takes a literal template whose placeholder count is checked at compile time (E311). `+` concatenates two strings.**

Rationale: values are immutable and there are no function values in data, so structural equality is total and is the only equality that means anything. It makes `example f(x) == Ok(...)` and contracts work without a `derive(Eq)` step.

- **Agents:**
  - They get `==` that does what Python's and Rust's derived `==` do.
  - Placeholder counts are checked at compile time, so a `format` bug is a check error, not a wrong string at runtime.
  - `"a" + b` with two strings is so common in training data that rejecting it would be noise. `String + Int` is an error (E305) whose fix suggests `format`.
  - Template strings `${...}` get a foreign-construct error (E112), not support. One way to format.
- **Checker:** equality needs no trait resolution, since every type has it. Ordering is limited to `Int` and `String`, which also keeps map keys and `sort` simple.
- **Maps iterate in key order**, so display and iteration are deterministic and two equal maps print the same.

### 5. Out-of-bounds indexing and failed contracts

**Recommendation: panic, with a stable code and a structured report. `xs[i]` panics (P001), and `xs.get(i)` returns `Option` for code that expects a miss. A false `requires` panics with P101 and blames the caller; a false `ensures` panics with P102 and blames the function. Contracts are checked in every run, not only test builds.**

Rationale: a contract violation or a bad index is a bug, not an error a caller should handle. A `Result` there would push `unwrap` noise into every caller and into the contracts themselves.

- **Agents:**
  - The 03 sample's `ensures xs[i] == target` reads naturally only if `xs[i]` is a plain value.
  - A panic report names the clause, the argument values and, for `ensures`, `result`. That is the counterexample an agent needs to fix the bug.
- **Checker:** nothing to check. Panics are runtime only.
- **Always on.** There is no release build in v0, so turning checks off would make `keel run` and `keel test` disagree.
- **Prior art:** Koka's `vector[i]` throws and `at(i)` returns `maybe` ([Koka std/core/vector.kk](https://raw.githubusercontent.com/koka-lang/koka/dev/lib/std/core/vector.kk)). That is the same pair of a panicking and a total accessor.
- **No user `panic`, `assert` or `unreachable`.** Contracts and exhaustive `match` cover those uses. Revisit if tasks show agents needing them.

### 6. Property generators without user-defined generics

**Recommendation: a fixed generator for every type, derived from its structure (spec §8.3), built from fast-check arbitraries. There are no custom generators. Input constraints are written as `requires` on the property, and cases that fail them are discarded. Every effect-free function with an `ensures` also gets an implicit property (§7.3).**

Rationale: the type alone determines the generator, so the checker needs no trait or instance machinery. `requires` is syntax agents already have, so filtering inputs adds no new construct.

- **Agents:**
  - A property is a function header plus a Boolean body.
  - The only thing to learn is that generators ignore your invariants, so you state them with `requires`.
  - The implicit contract property means a contract tests something even when the agent writes no property. That should help K6's "are contracts vacuous?" question.
- **Checker:** E309 guarantees every type has finite values, so generators always terminate. Recursive enums are generated with depth decay, bottoming out at depth 8.
- **Default seed is 0.** Every run of `keel test` gives the same result, and `--seed` explores further. That is the dst lesson about replayable failures, applied to properties.
- **Prior art:** MoonBit derives `Arbitrary` from types, and its own docs warn that derived generators ignore invariants ([MoonBit PBT blog](https://www.moonbitlang.com/blog/property-based-testing-moonbit), vendor). Deed generates inputs from contracts ([Deed README](https://github.com/deed-lang/deed), GitHub project).
- **Fix to 03's sample.** 03's `transfer_never_creates_money(a, b, n)` calls `transfer`, whose contract says `requires amount > 0`, with an arbitrary `n`. The first generated `n <= 0` would fail it with P101. The spec's version adds `requires n > 0` to the property.

---

## Other choices the spec makes

| Choice | Rationale |
|---|---|
| Upper/lower case of the first letter is syntax | Makes `Name {` a struct literal and `name` a binding without symbol tables, keeping the grammar LL(1) |
| Struct literals in `if`/`match`/contract position need parentheses (E008) | Rust's rule. Removes the only real LL(1) ambiguity, and Rust-trained agents know it |
| No shadowing (E205) | One name, one meaning per function. It keeps contracts unambiguous, and the fix is a rename |
| Struct update `S { f: v, ..base }` | Without it, immutable records are painful. It's Rust's syntax |
| No compound assignment, `++`, `loop` or C-style `for`; each gets a specific error with a fix (E103, E106, E115, E121) | One way to do each thing. The errors double as the **invented-syntax counter**: the E1xx range in `keel check --json` is the metric 03 asks for, with no transcript parsing |
| Fixed clause order: `requires`, `ensures`, `effects` | One canonical header |
| Line width 80 | It reproduces 03's hand-formatted samples, while 100 would not |
| Non-canonical format is a warning (W801), not an error | docs/06 says warning. The probe measures whether agents leave W801 in place. If they fight it, make it an error |
| Fuel and the recursion limit are counters, not time or host stack (§5.9) | Deterministic failures, docs/06 §5's "resource-limited, not time-limited". An agent's infinite loop fails the test instead of hanging the trial |
| Fixed default property seed (0) | Replays by default. The dst experiments showed that seeded replay is what helps agents |
| Implicit contract properties (§7.3) | Turns every `ensures` into a test with no extra code |
| No `while` divergence marker | Koka types `while` as divergent (`div`) and bounded `for` as total ([Koka std/core.kk](https://raw.githubusercontent.com/koka-lang/koka/dev/lib/std/core.kk)). Keel-lite checks no termination, so fuel covers it instead |
| The prefix checker must accept every valid program (spec §3.1) | A constrainer that rejects valid programs cut correctness by up to 81%, against gains of up to 54% when it was complete (Biagiola et al., ["When Constraints Backfire"](https://arxiv.org/abs/2606.21619), preprint). This matters only if K8 is tested, but the grammar is where it's decided |

## Departures from docs/06 and 03

| Where | docs/06 or 03 has | Keel-lite v0 has | Why |
|---|---|---|---|
| docs/06 §2.2, 03 sample | `path: Path` | `String` | A distinct path type adds a conversion to learn and measures nothing |
| docs/06 §2.2 | `Config.parse(text)`, a method on a user type | `parse_config(text)` | There are no user methods. Built-ins use method syntax, user functions use call syntax |
| docs/06 §2.2 | Effects inferred, required only on exported functions | Required on every effectful function | No modules or exports; see decision 1 |
| docs/06 §2.3 | `invariant` clauses | Not in v0 | Not needed by any planned measurement |
| docs/06 §2.3, 03 | Contracts checked in test builds | Checked always | There is no release build; see decision 5 |
| docs/06 §2.1 | "Mandatory trailing commas" | Optional in the grammar, required by canonical form in multi-line lists | Keeps the grammar simple. Canonical form makes them mandatory where they matter for diffs |
| 03 sample | `property transfer_never_creates_money` | Adds `requires n > 0` | The original fails on its own callee's precondition; see decision 6 |
| 03 sample | `Account { id: from.id, balance: ... }` | `Account { balance: ..., ..from }` | Struct update, the canonical way. The old form is still valid |
| 03 sample | `return Err(TransferError.InsufficientFunds { needed: amount, available: from.balance })` | The same, with `available` bound first | The original line is 89 columns, over the canonical 80 |

## Open items for a later version

- **Custom generators** or refinement of the built-in ones (`Int` in a range). Add them only if properties give up too often (T003) in the pilot.
- **Module-level effect ceilings** ("nothing in this file may touch `fs`"). These would give task C ("add a feature without adding effects") a checked rule instead of an oracle-lock check.
- **Float.**
- **Function-typed parameters** for user higher-order functions. Add them only if the pilot shows agents repeatedly hitting E119.
- **Points left open after the first spec review (2026-12-23).** An implementer should settle these and record the answer here:
  - exact spans for diagnostics other than E009, E309 and W801
  - whether a local may share a name with a built-in method
  - how `break` interacts with fuel accounting
  - the exact comment-attachment algorithm for `keel fmt`
  - how `fn main(args)` receives arguments that aren't valid UTF-8
