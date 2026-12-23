# Keel-lite v0 reference examples

- **Purpose:** the programs a Keel-lite implementation is tested against. Between them they use every construct in [keel-lite-v0.md](../keel-lite-v0.md), in both editions
- **Status:** written by hand against the spec; nothing has run them yet. When the first `keel` exists, a disagreement between it and these files is resolved by reading the spec: fix whichever is wrong, and fix the spec if it is ambiguous

---

## Layout and headers

Each `.keel` file is a complete program on its own. Run each one in its own project whose `keel.json` sets the edition from the file's header.

| Directory | Contents | What should happen |
|---|---|---|
| `.` | Correct programs | `keel check` reports nothing, `keel fmt --check` reports nothing, and `keel test` passes |
| `errors/` | One compile-time diagnostic each | `keel check --json` reports exactly the code in the header, at that line |
| `runtime/` | Programs that check cleanly, but whose tests fail or panic | `keel test --json` reports the code in the header, for the test at that line |

Every file starts with two machine-readable lines, then a one-line description and a blank line:

```keel
// edition: both | values-only | local-mutation
// expect: ok | <code> line <n>            (top level and errors/)
// expect-test: <code> [<code>] line <n>   (runtime/: the test result's code, then its panic's code)
```

- **`both`** means the file must give the same result under both editions. Run it twice.
- **Top-level programs marked `local-mutation`** also test the values-only edition. Under `values-only` they must fail with E701–E704 and nothing else.
- **Line numbers** count the header. A diagnostic's line is where its span starts. The exception is E005 (missing `;`), which points at the end of the statement that lacks it.
- **Canonical form.** The top-level programs are meant to be canonical (spec §10). Line widths were checked with a script, but the layout rules were applied by hand. `keel fmt --check` is the real test.

## Programs

| File | Edition | Main constructs |
|---|---|---|
| [transfer.keel](transfer.keel) | both | The 03 sample: struct, enum with and without fields, `Result`, `requires`, `ensures` with `match`, struct update, properties with `requires`, block examples, `fs.append`, an effectful example |
| [index_of_local.keel](index_of_local.keel) | local mutation | The 03 sample: `var`, `while`, assignment, `return` inside a loop |
| [index_of_values.keel](index_of_values.keel) | values only | The 03 sample: recursion. A 20,000-element example that needs the self-tail-call rule (§5.9) |
| [word_count_values.keel](word_count_values.keel) | values only | `Map`, `fold` with a named function, lambdas with tuple patterns, `sort_by`, `entries`, `join`, `format` |
| [word_count_local.keel](word_count_local.keel) | local mutation | The same program with `for`, `continue`, `break` and `var` of a `Map` |
| [sort_values.keel](sort_values.keel) | values only | docs/06's `sort` contracts (`is_sorted`, `is_permutation_of`), `fold([], f)`, `Option` `?`, `min`/`max`/`get` |
| [sort_local.keel](sort_local.keel) | local mutation | Nested loops with `break`, `for (i, x) in xs.enumerate()`, copying a `var` into a `let` before a lambda, a property with `var` |
| [rle_values.keel](rle_values.keel) | values only | Tuples, `.0`/`.1`, a guarded tuple pattern, ranges, `\|_\|`, a round-trip property |
| [rle_local.keel](rle_local.keel) | local mutation | The same program with loops, `for _ in 0..n` |
| [expr_eval.keel](expr_eval.keel) | both | Recursive enum, nested and guarded patterns, `..` in field patterns, `?` on `Result`, Int literal patterns, `ensures` checked by the implicit contract property, broken-out struct literals in `match` arms |
| [config.keel](config.keel) | both | `fs.read`, `fs.exists`, `fs.write_string`, `map_err` into an enum that wraps `IoError`, field shorthand, `let` struct pattern, `if` as a value, `main(args)`, `console.print`, effectful examples in the simulated file system, an `IoError.NotFound` pattern |
| [dice.keel](dice.keel) | both | `clock.now`, `random.int`, effects passed up through callers, a `Bool` match, `return;`, effectful properties, the simulated clock's values |
| [tree.keel](tree.keel) | both | Recursion through `List` in a struct, named functions passed to `map`, `Option<Option<T>>` patterns, generators for a recursive type |
| [text.keel](text.keel) | both | String and Int built-ins, `else if`, string and negative-integer literal patterns, several `requires` and `ensures`, `Result<_, String>`, integer division and remainder signs |

## Errors and runtime failures

`errors/` has one file per diagnostic, named after its code. It covers:

- syntax: E005, E007, E008, E009
- constructs from other languages: E101–E124, a selection
- names: E201–E210
- types: E301–E312
- patterns: E401, E403
- effects: E501–E503, W501
- contracts and tests: E602–E605
- edition rules: E701–E708
- format: W801, W802

`runtime/` covers every panic code except P006, and every test code T001–T004.

Codes in the spec with no example yet: E001–E004, E006, E108, E109, E111, E115, E117, E118, E121, E123, E202, E204, E207, E209, E211, E304, E306, E307, E308, E310, E313–E315, E402, E404, W401, E504, E505, E601, E704 and P006. Add one file per code as the implementation reaches them.
