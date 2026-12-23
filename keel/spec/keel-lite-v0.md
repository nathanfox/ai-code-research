# Keel-lite v0

- **What:** the full definition of Keel-lite, a small language that compiles to TypeScript. It covers syntax, types, effects, contracts, tests, formatting and the diagnostics that `keel check --json` emits
- **Version:** `keel-lite-0`, draft of 2026-12-23
<!-- begin SRC -->
- **Editions:** *values only* and *local mutation*. They differ only in whether function bodies may use `var`, assignment and loops (§0.2). This source file holds both; `make-editions.sh` writes each edition separately (Appendix A)
<!-- end SRC -->
- **Edition:** values only **[VO]**
- **Edition:** local mutation **[LM]**
- **Readers:** programmers (human or agent) writing Keel-lite, and whoever implements `keel`

---

## 0. About this document

### 0.1 Conventions

- *Must*, *must not* and *is an error* describe what `keel check` enforces. Each rule that produces a diagnostic gives its code in brackets, such as [E301]. §12 lists every code.
- Grammar is written in EBNF (§3). `"x"` is a literal token, `[ a ]` means optional, `{ a }` means zero or more, and `( a | b )` is a choice.
- Code samples are in canonical format (§10).

### 0.2 Editions

Every project has a `keel.json` at its root:

```json
{ "spec": "keel-lite-0", "edition": "values-only" }
```

`edition` is `"values-only"` or `"local-mutation"`.

<!-- begin VO -->
**[VO]** This is the **values-only** edition. Keel-lite has no mutable variables and no loops. To repeat work, use recursion or the list methods `map`, `filter` and `fold` (§9.3). A self-recursive call in tail position runs in constant stack space (§5.9), so recursion over long lists is safe.
<!-- end VO -->
<!-- begin LM -->
**[LM]** This is the **local-mutation** edition. Function bodies may declare `var` locals, reassign them, and use `while` and `for` loops with `break` and `continue`. Values themselves never change: reassigning a `var` rebinds a name, and `xs = xs.push(x)` builds a new list. A function that uses `var` internally is still pure. Contracts are always written without mutation (§7.1).
<!-- end LM -->

---

## 1. A first program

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
    let available = from.balance;
    return Err(TransferError.InsufficientFunds { needed: amount, available });
  }
  Ok((
    Account { balance: from.balance - amount, ..from },
    Account { balance: to.balance + amount, ..to },
  ))
}

property transfer_conserves_money(a: Account, b: Account, n: Int)
  requires n > 0
{
  match transfer(a, b, n) {
    Ok((x, y)) => x.balance + y.balance == a.balance + b.balance,
    Err(_) => true,
  }
}

fn record_transfer(log: String, from: Account, to: Account, amount: Int)
  -> Result<(), IoError>
  effects { fs.append }
{
  fs.append(log, format("{} -> {}: {}\n", from.id, to.id, amount))
}
```

A program is every `.keel` file under the project root (hidden directories excluded). All files share one namespace. There are no imports, and the order of definitions does not matter.

---

## 2. Lexical structure

- **Encoding.** Source is UTF-8. Columns in diagnostics count Unicode code points, starting at 1.
- **Whitespace.** Spaces, tabs and newlines separate tokens and are otherwise insignificant. Canonical format uses spaces only (§10).
- **Comments.** `//` to end of line. There are no block comments [E123].
- **Identifiers.**
  - `LIDENT` is `[a-z_][A-Za-z0-9_]*` and names variables, functions, fields and effect namespaces. Lower-case names should be `snake_case` [W802].
  - `UIDENT` is `[A-Z][A-Za-z0-9]*` and names types and enum variants.
  - The case of the first letter is part of the syntax. `_` on its own is the wildcard token, not an identifier.
- **Integer literals.** Decimal digits, with optional `_` separators: `0`, `42`, `1_000_000`. There are no floating-point literals [E111]. A negative number is unary `-` applied to a literal.
- **String literals.** `"..."` on one line. Escapes are `\n`, `\t`, `\r`, `\\`, `\"` and `\u{XXXX}` (1–6 hex digits) [E004]. There are no template strings or interpolation [E112].
- **Keywords.** `fn`, `struct`, `enum`, `let`, `if`, `else`, `match`, `return`, `requires`, `ensures`, `effects`, `example`, `property`, `true`, `false`.
  - **[LM]** Also `var`, `while`, `for`, `in`, `break` and `continue`.
  - **[VO]** `var`, `while`, `for`, `in`, `break` and `continue` are reserved. Using them is an error [E701–E704].
- **Reserved constructors.** `Some`, `None`, `Ok`, `Err`.
- **Reserved names.** `result` (§7), the effect namespaces `fs`, `clock`, `random` and `console` (§6), the built-in namespaces `List`, `Map` and `IoError`, and the built-in type names `Int`, `Bool`, `String`, `Option` and `Result`. None of them may be declared [E209].
- **Foreign words.** These are not Keel-lite. Each has its own diagnostic, which suggests the Keel-lite construct to use instead (§12.2): `class`, `interface`, `trait`, `impl`, `try`, `catch`, `throw`, `null`, `nil`, `undefined`, `const`, `mut`, `async`, `await`, `import`, `export`, `pub`, `new`, `function`, `loop`, `type`, `as`.
- **Operators and punctuation.**

  ```
  + - * / % == != < <= > >= && || ! = ? .. . , : ; -> => | ( ) [ ] { }
  ```

  The lexer has no `>>` token, so `List<List<Int>>` closes with two `>` tokens. Foreign operators (`+=`, `-=`, `++`, `--`, `===`, `!==`, `::`, `=>` used as an arrow function) are lexed so that they can be reported precisely [E103, E106, E113, E118, E110].

---

## 3. Grammar

### 3.1 Properties

- The grammar is **LL(1)**: a parser decides each step by looking at the next token only. The places where this needs care are the expression-or-assignment statement (§3.3, left-factored) and struct literals in conditions (§3.4).
- **Prefix checking.** Because the grammar is LL(1), a text is a viable prefix of some program exactly when the parser has not yet reported an error before reaching end of input. A tool that answers "can this prefix still be completed?" must accept every prefix of every program `keel check` accepts. Rejecting a valid program is a bug, not a limitation.
- After the first syntax error in a file, `keel check` reports that error and skips type checking for that file. Foreign constructs (E1xx) are syntax errors.
  - **[VO]** So are E701–E704.
- **Resolved choices.** Some points are written here instead of in the EBNF:
  - `return` takes an operand whenever the next token can start an expression.
  - A block-like expression (`if`, `match`, a block) at the start of a statement ends at its `}`. As in Rust, `if c { a }\n-x;` is two statements, not a subtraction.
  - Alternatives that start with `UIDENT` (in `primary` and `pattern`) are left-factored on the token after it.
  - `?` followed by a token that can start an expression is the conditional operator [E116], not the `?` operator.
- **Lexer choices.** After `.`, digits form an `INT` only, so `t.0.1` is two tuple accesses. Elsewhere, digits `.` digits is a float literal [E111]. In a type, a `>=` token is read as `>` followed by `=`.

`List1(X)` is shorthand for one or more `X` separated by commas, with an optional trailing comma. `List0(X)` is the same, except that it may be empty:

```ebnf
List1(X) = X [ "," [ List1(X) ] ] ;
List0(X) = [ List1(X) ] ;
```

### 3.2 Items

```ebnf
file        = { item } EOF ;
item        = fn_decl | struct_decl | enum_decl | example | property ;

struct_decl = "struct" UIDENT "{" List0(field_decl) "}" ;
field_decl  = LIDENT ":" type ;
enum_decl   = "enum" UIDENT "{" List1(variant) "}" ;
variant     = UIDENT [ "{" List1(field_decl) "}" ] ;

fn_decl     = "fn" LIDENT "(" List0(param) ")" [ "->" type ]
              { requires } { ensures } [ effects ] block ;
param       = LIDENT ":" type ;
requires    = "requires" expr<nostruct> ;
ensures     = "ensures" expr<nostruct> ;
effects     = "effects" "{" List1(effect_label) "}" ;
effect_label = LIDENT "." LIDENT ;

example     = "example" ( effects block | expr<any> ) ;
property    = "property" LIDENT "(" List0(param) ")"
              { requires } [ effects ] block ;
```

- Clauses come in the order `requires`, `ensures`, `effects` [E009].
- An omitted return type means `()`.
- `example` either takes an expression, or takes an `effects` clause followed by a block. An `example` whose expression starts with `{` is a block expression.

### 3.3 Statements and blocks

```ebnf
block       = "{" { stmt } "}" ;            (* the tail is expr_stmt's ε case *)
stmt        = let_stmt
            | var_stmt                                      (* [LM] *)
            | while_stmt                                    (* [LM] *)
            | for_stmt                                      (* [LM] *)
            | expr_stmt ;
let_stmt    = "let" pattern [ ":" type ] "=" expr<any> ";" ;
var_stmt    = "var" LIDENT [ ":" type ] "=" expr<any> ";" ;   (* [LM] *)
while_stmt  = "while" expr<nostruct> block ;                (* [LM] *)
for_stmt    = "for" pattern "in" expr<nostruct> block ;     (* [LM] *)
expr_stmt   = expr<any> ( ";" | "=" expr<any> ";" | ε ) ;
```

<!-- begin VO -->
- **[VO]** The parser accepts `x = e;` only so that it can report it: assignment is an error in this edition [E702].
<!-- end VO -->
- **`expr_stmt` is left-factored.** The parser reads an expression, then decides on the next token:
  - `;` makes it a statement.
  - **[LM]** `=` makes it an assignment, and the expression must be a plain variable name [E104, E105].
  - `}` makes it the block's tail expression.
  - Anything else is allowed only when the expression is *block-like* (`if`, `match` or a block). A block-like expression used as a statement needs no `;`.
- A block's value is its tail expression. With no tail, the block has type `()`, or `Never` if its last statement has type `Never` (§5.2).

### 3.4 Expressions

`expr<any>` and `expr<nostruct>` are the same grammar, except that in `nostruct` a `UIDENT` (or `UIDENT "." UIDENT`) is never followed by a struct body. This removes the ambiguity in `if p == Point { ... }`. `nostruct` is used in `if` conditions, `match` scrutinees and contract clauses.
**[LM]** It is also used in `while` conditions and `for` iterables.
To use a struct or variant literal there, wrap it in parentheses [E008]. Inside any bracket (`(`, `[`, `{`) the mode returns to `any`.

```ebnf
expr<m>     = lambda<m> | or<m> ;
lambda<m>   = "|" List1(pattern) "|" expr<m> ;
or<m>       = and<m> { "||" and<m> } ;
and<m>      = cmp<m> { "&&" cmp<m> } ;
cmp<m>      = range<m> [ cmp_op range<m> ] ;
cmp_op      = "==" | "!=" | "<" | "<=" | ">" | ">=" ;
range<m>    = add<m> [ ".." add<m> ] ;
add<m>      = mul<m> { ( "+" | "-" ) mul<m> } ;
mul<m>      = unary<m> { ( "*" | "/" | "%" ) unary<m> } ;
unary<m>    = ( "-" | "!" ) unary<m> | postfix<m> ;
postfix<m>  = primary<m> { "." LIDENT [ args ] | "." INT | "[" expr<any> "]" | "?" } ;
args        = "(" List0(expr<any>) ")" ;

primary<m>  = INT | STRING | "true" | "false"
            | "(" [ expr<any> [ "," List0(expr<any>) ] ] ")"   (* unit, parens, tuple *)
            | "[" List0(expr<any>) "]"
            | LIDENT [ args ]
            | ( "Some" | "Ok" | "Err" ) "(" expr<any> ")" | "None"
            | UIDENT "." UIDENT [ struct_body ]         (* struct_body only when m = any *)
            | UIDENT "." LIDENT args                    (* Map.new() *)
            | UIDENT struct_body                        (* only when m = any *)
            | "if" expr<nostruct> block [ "else" ( if_tail | block ) ]
            | "match" expr<nostruct> "{" List1(arm) "}"
            | "return" [ expr<m> ]
            | "break"                                   (* [LM] *)
            | "continue"                                (* [LM] *)
            | block ;
if_tail     = "if" expr<nostruct> block [ "else" ( if_tail | block ) ] ;
struct_body = "{" fields "}" ;
fields      = [ field_init [ "," fields ] | ".." expr<any> ] ;
field_init  = LIDENT [ ":" expr<any> ] ;
arm         = pattern [ "if" expr<any> ] "=>" expr<any> ;
```

- **Precedence**, lowest first: lambda, `||`, `&&`, comparison, `..`, `+ -`, `* / %`, unary, postfix. Binary operators are left-associative.
- **Non-associative operators.** Comparison and `..` don't chain. `a < b < c` is an error [E007].
- **Tuples.**
  - `()` is the unit value.
  - `(e)` is a parenthesised expression.
  - `(e1, e2, ...)` is a tuple with at least two elements.
  - `(e,)` is an error [E006].
- **Field shorthand.** `Account { id, balance }` means `Account { id: id, balance: balance }`.
- **Struct update.** `..base` must come last, and copies every field not listed [E208].
- `return` with no operand returns `()`.

### 3.5 Patterns and types

```ebnf
pattern     = "_" | LIDENT | INT | "-" INT | STRING | "true" | "false"
            | "(" pattern "," List1(pattern) ")"
            | "(" ")"
            | ( "Some" | "Ok" | "Err" ) "(" pattern ")" | "None"
            | UIDENT "." UIDENT [ field_pats ]
            | UIDENT field_pats ;
field_pats  = "{" fpats "}" ;
fpats       = [ LIDENT [ ":" pattern ] [ "," fpats ] | ".." ] ;

type        = "Int" | "Bool" | "String"
            | "(" [ type "," List1(type) ] ")"          (* unit or tuple *)
            | "List" "<" type ">" | "Option" "<" type ">"
            | "Map" "<" type "," type ">" | "Result" "<" type "," type ">"
            | UIDENT ;
```

- A lower-case name in a pattern always binds a new variable.
- An enum variant is always written with its type: `TransferError.SameAccount`.
- `..` in a field pattern ignores the remaining fields.
- There are no or-patterns, list patterns or range patterns.

---

## 4. Types

| Type | Values | Notes |
|---|---|---|
| `Int` | Mathematical integers, unbounded | Never overflows (§5.4) |
| `Bool` | `true`, `false` | |
| `String` | Sequences of Unicode code points | `len` counts code points |
| `()` | `()` | The unit type |
| `(A, B, ...)` | Tuples of two or more | |
| `List<T>` | Finite, immutable sequences | Indexed from 0 |
| `Map<K, V>` | Finite, immutable maps | `K` must be `Int` or `String` [E308]. Iteration is in ascending key order |
| `Option<T>` | `Some(v)`, `None` | |
| `Result<T, E>` | `Ok(v)`, `Err(e)` | |
| `IoError` | `IoError.NotFound { path: String }`, `IoError.Other { message: String }` | Built-in enum |
| `struct S` | Records with named fields | Nominal |
| `enum E` | Tagged variants, each with optional named fields | Nominal |

- **Type equality.** User types are nominal. Built-in types are structural. There are no type aliases.
- **No user-defined generics.** `List`, `Map`, `Option` and `Result` are the only parameterised types, and only built-in functions have generic signatures [E114].
- **No function types.** A function type cannot be written, so a function value cannot be stored, passed to a user function or returned [E119]. Lambdas and function names appear only as arguments to built-in higher-order methods (§5.8).
- **Finite types.** A user type may refer to itself, directly or through other types, only through an enum variant's fields, a `List`, a `Map` or an `Option`. At least one variant of each recursive enum must not be recursive [E309]. This guarantees that every type has finite values, so property generators always terminate (§8.3).
- **Ordered types.** `<`, `<=`, `>` and `>=`, `sort`, `is_sorted`, `min`, `max` and map keys are defined on `Int` and `String` only [E307, E314].
- **Equality.** `==` and `!=` are defined on every type and compare structurally (§5.5).
- **`Never`** is the type of `return`. It cannot be written. It fits any expected type.
  - **[LM]** `break` and `continue` also have type `Never`.

---

## 5. Typing and evaluation

### 5.1 How the checker works

Type checking is **bidirectional and local**. Every function parameter, return type and struct field is annotated. Inside a body, the checker either *infers* an expression's type from its parts, or *checks* it against an expected type when the context supplies one.

An expected type comes from:

- a `let` annotation
- **[LM]** a `var` annotation, and the variable's type for an assignment
- a parameter of a built-in method (§9)
- `Option<T>` or `Result<T, E>`, for the argument of `Some`, `Ok` or `Err`
- a parameter of the function being called
- the return type, for a tail expression or `return`
- a struct field
- the other operand of `==` or `!=`
- the first element of a list literal, for the rest
- the expected type of the whole expression, for `if` branches and `match` arms

Some expressions can't be inferred without an expected type: `[]`, `None`, `Ok(e)`, `Err(e)` and `Map.new()`. Using one with no context is an error, and the fix is to add an annotation such as `let xs: List<Int> = [];` [E302]. There is no global inference.

**Error recovery.** An expression with a type error gets the *error type*, which fits any expected type and has every method. A name bound to it stays in scope. No diagnostic is reported about an expression whose type involves the error type, so each mistake is reported once.

Γ is the set of variables in scope, each with a type. Δ is the effect set of the enclosing function (§6). R is its return type.
**[LM]** Γ also records which variables are `var`s.

### 5.2 Rules by form

| Form | Rule | Type |
|---|---|---|
| `42`, `"s"`, `true`, `()` | | `Int`, `String`, `Bool`, `()` |
| `x` | `x` in Γ [E201] | Γ(x) |
| `[e1, ..., en]` | All elements have one type T. With n = 0, T comes from the expected type | `List<T>` |
| `(e1, ..., en)` | | `(T1, ..., Tn)` |
| `S { f: e, ..b }` | Each field of `S` is given exactly once, unless `..b` with `b : S` is present [E208] | `S` |
| `E.V` / `E.V { f: e }` | Every field of the variant is given. `..b` is not allowed | `E` |
| `Some(e)` / `None` | `None` needs an expected `Option<T>` | `Option<T>` |
| `Ok(e)` / `Err(e)` | The other type parameter comes from the expected type | `Result<T, E>` |
| `f(e1, ..., en)` | `f` is a user function with n parameters [E206]. Each `ei` is checked against its parameter type. eff(f) ⊆ Δ [E502] | f's return type |
| `e.f` | `e : S` and `S` has field `f` [E203] | the field's type |
| `e.0`, `e.1`, … | `e` is a tuple long enough [E313] | element type |
| `e.m(args)` | `m` is a built-in method for e's type (§9) [E203] | per §9 |
| `e[i]` | `e : List<T>`, `i : Int` | `T` |
| `e?` | See §5.7 | |
| `a + b` | Both `Int`, or both `String` (concatenation) [E305] | same as operands |
| `a - b`, `a * b`, `a / b`, `a % b`, `-a` | `Int` [E305] | `Int` |
| `a == b`, `a != b` | Same type [E301] | `Bool` |
| `a < b` etc. | Both `Int` or both `String` [E307] | `Bool` |
| `a && b`, `a \|\| b`, `!a` | `Bool` | `Bool` |
| `a..b` | Both `Int` | `List<Int>` |
| `if c { A } else { B }` | `c : Bool` [E306]. A and B have the same type, or one is `Never` | that type |
| `if c { A }` | A has type `()` or `Never` [E310] | `()` |
| `match s { p => e, ... }` | Every pattern fits s's type [E402]. Arms have one type. Exhaustive (§5.6) | the arms' type |
| `{ stmts; e }` | | type of `e`, or see §3.3 |
| `return e` | `e` is checked against R. Not allowed in contracts or tests [E602] | `Never` |
| `\|p, ...\| e` | Only as an argument to a built-in (§5.8) | |
| `let p: T = e;` | `p` is irrefutable [E403]. Its names are not already in scope (see below) [E205] | |
| **[LM]** `var x: T = e;` | `x` is not already in scope [E205] | |
| **[LM]** `x = e;` | `x` is a `var` [E706, E708]. `e` checks against Γ(x) | |
| **[LM]** `while c { B }` | `c : Bool`, `B : ()` | `()` |
| **[LM]** `for p in e { B }` | `e : List<T>`. `p` is irrefutable for `T`. `B : ()` | `()` |
| **[LM]** `break`, `continue` | Inside a loop, and not inside a lambda that is inside it [E705] | `Never` |

- **No shadowing.** A binding may not reuse a name that is already in scope: a parameter, an earlier `let`, or an enclosing pattern or lambda parameter [E205].
  - Sibling scopes don't clash. Two `match` arms, two lambdas or two blocks may each bind `x`.
  - **[LM]** The same rule applies to `var`.
  - Each contract clause is its own scope, containing only the parameters (and `result` in `ensures`). A name bound inside a contract may be bound again in the body: `ensures match result { Some(i) => ... }` doesn't stop the body from declaring its own `i`.
  - A local may not have the name of a top-level function [E205].
- **No missing tail.** If a function's body has type `()` but its return type is something else, the error is [E312], and the fix is to add a tail expression.

### 5.3 Evaluation

- Evaluation is strict, call-by-value and left to right. Arguments are evaluated before the call. `&&` and `||` short-circuit.
- **Values are immutable.** Every built-in that "changes" a list, map or string returns a new value. Assigning to a field (`a.balance = 1`) [E104] or an element (`xs[i] = v`) [E105] is an error. Write `Account { balance: 1, ..a }` or `xs.set(i, v)` instead.
- **[LM]** A `var` rebinds a local name, nothing more. Because no value can change, nothing outside a function can observe its `var`s. A function with no `effects` clause is pure whichever edition it is written in.

### 5.4 Integers

- `Int` is an arbitrary-precision integer. It never overflows or wraps.
- `/` truncates toward zero, and `%` takes the sign of the dividend: `-7 / 2 == -3` and `-7 % 2 == -1`.
- Division or remainder by zero panics [P003].

### 5.5 Equality and display

- **`==` is structural**:
  - Integers, booleans and units compare by value.
  - Strings compare code point by code point.
  - Tuples, lists, structs and enum values compare element-wise or field-wise (enums also compare the variant).
  - Maps are equal when they have the same keys, each mapped to equal values.
- **There is no reference identity**, and no way to observe one.
- **String ordering** is lexicographic by code point.
- **Display.** `format` and `to_string` render values in *display form*:
  - Integers in decimal.
  - `true` and `false`.
  - A top-level `String` without quotes.
  - Everything else as the literal that would construct it, with nested strings quoted and escaped. For example `Account { id: 1, balance: 5 }`, `Some("a")`, `[1, 2]`, `(1, "x")` and `TransferError.SameAccount`.
  - A map prints as `Map.from([(1, "a"), (2, "b")])`, in key order. `Map.from` is not a function; the form is display only.

### 5.6 Match and exhaustiveness

- Arms are tried in order. A guard (`p if cond => e`) is evaluated only when the pattern matches. Guard expressions are pure.
- Every `match` must be **exhaustive**. The checker uses a usefulness analysis over enum variants, `Option`, `Result`, `Bool`, `()` and tuples.
  - Integer and string literal patterns never cover their type, so they need a final `_` or binding arm.
  - Guarded arms don't count toward coverage.
- A missing case is an error that names an uncovered value, for example `missing: TransferError.InsufficientFunds { .. }` [E401]. The fix adds an arm for it.
- An arm that can never match is a warning [W401].

### 5.7 `Result`, `Option` and `?`

There are no exceptions. A function that can fail returns `Result<T, E>` or `Option<T>`.

- `e?` where `e : Result<T, E>` is allowed only in a function whose return type is `Result<U, E>`, with **the same** `E` [E303, E304].
  - With `Ok(v)` it evaluates to `v`.
  - With `Err(x)` the function returns `Err(x)`.
  - To convert errors, write `e.map_err(|x| Wrapped.Io { inner: x })?`.
- `e?` where `e : Option<T>` works the same way in a function returning `Option<U>`.
- `?` is not allowed inside lambdas, contracts, examples or properties [E602].

### 5.8 Lambdas and higher-order built-ins

- A lambda `|p1, ..., pn| e` may appear **only as an argument to a built-in method** that takes a function (§9), such as `map`, `filter` or `fold`. A top-level function name may appear in the same position, for example `xs.map(double)`.
- Anywhere else, a lambda is an error [E120].
- **Parameter types are never written.** They come from the method's signature.
- **Purity.** A lambda body is checked with Δ = ∅, so it may not perform effects or call effectful functions [E503]. A function name passed as an argument must have no effects.
- **[LM]** A lambda may read parameters and `let` bindings. It may not mention a `var` [E707]. Copy the value first: `let limit = n; xs.filter(|x| x < limit)`.
- `return` and `?` are not allowed in a lambda body [E602].
- **[LM]** Nor are `break` and `continue` [E705].

### 5.9 Recursion, stack and fuel

- **Self tail calls.** A direct self-call in tail position runs in constant stack. Tail position is the function body's tail expression, the tail of an `if` branch, `match` arm or block that is itself in tail position, or the operand of `return`. A function with an `ensures` clause doesn't get this guarantee, because each nested call's `ensures` must be checked when it returns, so its self-calls count toward the limit below.
- **Other recursion.** Any other recursion may nest at most 10,000 calls deep. The 10,001st nested call panics [P004]. The limit is a counter, not the host's stack size, so it is the same on every machine.
- **Fuel.** Under `keel test`, each function call uses one unit of *fuel*.
  - **[LM]** So does each loop iteration.
  - A built-in that builds or visits a list, map or string uses one unit per element or code point, so `0..1_000_000_000` runs out of fuel instead of memory. This includes `==` on lists and maps, `format`, `contains`, `is_permutation_of` and every other built-in whose work grows with its input.
  - Each example, and each property case, gets 10,000,000 units (`--fuel N` changes this). Running out panics [P005], so an infinite loop or recursion fails reproducibly instead of hanging. `keel run` has no fuel limit.
- Keel-lite does not check termination.

### 5.10 Panics

A *panic* stops the program. A panic cannot be caught. Panics are deterministic: the same inputs give the same panic at the same place.

| Code | Cause |
|---|---|
| P001 | Index out of range: `xs[i]`, `xs.set(i, v)`, `s.slice(a, b)` |
| P002 | `unwrap()` on `None` or `Err` |
| P003 | Division or remainder by zero |
| P004 | Recursion deeper than 10,000 non-tail calls |
| P005 | Fuel exhausted (`keel test` only) |
| P006 | Invalid argument to a built-in, such as a negative count or an empty `random.int` range |
| P101 | A `requires` clause was false. The caller is blamed |
| P102 | An `ensures` clause was false. The function is blamed |

Under `keel run`, a panic prints a JSON report (§11.3) and exits with status 101. Under `keel test`, a panic fails the current example or property case.

---

## 6. Effects

### 6.1 Effect labels

A function that touches the outside world must declare it. Effects reach code only through these built-in operations, called by their namespaced names. Each operation needs one effect label:

| Label | Operation | Type |
|---|---|---|
| `fs.read` | `fs.read_to_string(path)` | `(String) -> Result<String, IoError>` |
| `fs.read` | `fs.exists(path)` | `(String) -> Bool` |
| `fs.write` | `fs.write_string(path, text)` | `(String, String) -> Result<(), IoError>` |
| `fs.append` | `fs.append(path, text)` | `(String, String) -> Result<(), IoError>` |
| `clock.now` | `clock.now_ms()` | `() -> Int` |
| `random.int` | `random.int(lo, hi)` | `(Int, Int) -> Int`, uniform in `[lo, hi)`. Panics if `hi <= lo` [P006] |
| `console.print` | `console.print(text)` | `(String) -> ()`. Writes `text` and a newline to standard output |

There is no ambient time, randomness, network, environment, threads or global state. Paths are relative to the project root. `fs.append` creates a missing file.

### 6.2 Checking

- The **effect set** Δ of a function is its `effects { ... }` clause, or ∅ if it has none.
- An operation with label ℓ may be called only if ℓ ∈ Δ [E501]. The fix adds ℓ to the clause.
- In a pure context (below), the error is [E503] instead of E501 or E502, since no clause can be added there.
- A user function `g` may be called only if eff(g) ⊆ Δ [E502]. The diagnostic lists the missing labels.
- A label must be one from §6.1 [E504], and appear only once in a clause [E505].
- A declared label that the body never needs, directly or through a call, is a warning [W501]. The fix removes it. A use inside a lambda counts as needed, since it's already reported as E503.
- Effects are never inferred. Every function that needs an effect declares it, so a signature always shows everything the function can do.
- **Pure contexts.** Lambdas, contracts and guards have Δ = ∅. An example or property has Δ equal to its own `effects` clause, or ∅ without one [E503].

### 6.3 Runtimes

- `keel run` binds the operations to the real file system, clock, a randomness source and standard output.
- `keel test` binds them to a **simulated runtime**, created fresh for each example and each property case:
  - an in-memory file system that starts empty. As in `keel run`, reading a missing file gives `IoError.NotFound { path }`
  - a clock whose first call returns 0, and each later call 1 more
  - random numbers drawn from the test seed
  - output captured, not printed

So every test is deterministic and replays from its seed.

---

## 7. Contracts

### 7.1 Syntax and typing

```keel
fn index_of(xs: List<Int>, target: Int) -> Option<Int>
  ensures match result {
    Some(i) => xs[i] == target && !xs.take(i).contains(target),
    None => !xs.contains(target),
  }
{
  index_from(xs, target, 0)
}
```

- **What a clause is.** `requires e` and `ensures e` are Boolean expressions [E601]. A function may have any number of each, and they are combined with `&&`.
- **What a clause can see.** `requires` sees the parameters. `ensures` also sees `result`, the returned value [E210].
- **No `old`.** Parameters are immutable values, so a parameter in `ensures` already means its value at entry.
- **What may appear in a clause.** A contract is an expression in `nostruct` mode (§3.4). It may call pure user functions and built-ins, use `match`, `if`, `let` blocks and lambdas.
- **What may not.** Effects [E503], `?` or `return` [E602].
- **[LM]** Contracts are written without mutation: no `var`, assignment or loop [E603]. Example and property blocks may use them.

### 7.2 Runtime checking

Contracts are checked on every call, under both `keel test` and `keel run`. There is no build mode that turns them off.

1. Arguments are evaluated. Each `requires` clause is evaluated in order. The first false one panics with [P101]. The report gives the clause text, the argument values and the caller's location.
2. The body runs.
3. On normal return, each `ensures` clause is evaluated with `result` bound. The first false one panics with [P102]. The report gives the clause, the arguments and `result`.
4. While a contract is being evaluated, the contracts of functions it calls are not checked. This stops a contract that calls its own function from recursing forever.
5. A panic inside a contract, such as `xs[i]` out of range, is reported as that panic, noting which contract was being checked.

### 7.3 Implicit contract properties

For every function that has at least one `ensures` clause and no effects, `keel test` also runs an **implicit property**:

1. It generates arguments from the parameter types (§8.3).
2. It discards arguments that fail `requires`.
3. It calls the function. A P102 or another panic is a failure [T004], reported with a shrunk counterexample.

Implicit properties use the same runs, seed, shrinking and T003 give-up rule as written properties (§8.2). They also run when the function is reached by name, as in `xs.fold([], f)`, since contracts are checked on every call however it is made. Use `--no-implicit` to turn them off. With implicit properties, a contract is a test even when nobody has written a property for it.

---

## 8. Examples and properties

### 8.1 `example`

```keel
example index_of([5, 7, 9], 7) == Some(1)

example {
  let a = Account { id: 1, balance: 10 };
  let b = Account { id: 2, balance: 0 };
  let paid = Account { id: 1, balance: 5 };
  let received = Account { id: 2, balance: 5 };
  transfer(a, b, 5) == Ok((paid, received))
}

example effects { fs.append, fs.read } {
  let a = Account { id: 1, balance: 10 };
  let b = Account { id: 2, balance: 0 };
  let written = record_transfer("log.txt", a, b, 5);
  written == Ok(()) && fs.read_to_string("log.txt") == Ok("1 -> 2: 5\n")
}
```

- An example is a `Bool` expression [E604] that `keel test` evaluates. It passes if the expression is `true`.
- If the outermost operator is `==` or `!=`, a failure reports both sides [T001].
- An example has no name. It is identified by file and line.
- An example with an `effects` clause runs in a fresh simulated runtime (§6.3).
- **[LM]** An example's block may use `var` and loops.

### 8.2 `property`

```keel
property sort_is_idempotent(xs: List<Int>) {
  sort(sort(xs)) == sort(xs)
}
```

- A property is a named `Bool` block, run once per *case* with generated arguments.
- `requires` clauses on a property filter the generated arguments. A case whose `requires` is false is discarded, not failed.
  - A property must state the preconditions of the functions it calls. A P101 raised *inside* the body is a failure, because it means the property called something with input it doesn't accept.
- By default each property runs **100 cases**. `--runs N` changes this, and the seed defaults to **0**. With a fixed seed, every run of `keel test` gives the same result. `--seed S` picks another seed.
- A failure, whether `false` or a panic, is shrunk to a minimal counterexample. It is reported with the seed and case number, so `keel test --seed S --only NAME` replays it [T002].
- More than `10 × runs` discards in a row means the property gives up [T003]. The fix is to weaken the `requires` or to restructure the parameters.
- A property with an `effects` clause runs each case in a fresh simulated runtime.
- **[LM]** A property's block may use `var` and loops.

### 8.3 Generators

Every type has a built-in generator. Generators are derived from the type alone. There is no way to write a custom generator in v0.

| Type | Generated values | Shrinks toward |
|---|---|---|
| `Int` | Half the time in `[-10, 10]`, 30% in `[-100, 100]`, 20% in `[-1000, 1000]` | `0` |
| `Bool` | `true`, `false` | `false` |
| `String` | Length 0–16, mostly printable ASCII, sometimes other code points | `""` |
| `List<T>` | Length 0–16 | shorter lists, then smaller elements |
| `Map<K, V>` | 0–16 entries | fewer entries |
| `Option<T>` | `None` about 1 time in 5 | `None` |
| `Result<T, E>` | Either variant, evenly | `Ok` |
| tuple, `struct` | Each field independently | each field |
| `enum` | A variant chosen evenly, then its fields | the first non-recursive variant |

- **Recursive types.** Values of a recursive type get smaller with nesting depth: recursive variants become rarer, and lists and maps inside the type get shorter. At depth 8, every recursive position gets a non-recursive variant, an empty list or map, or `None`. A generated value has at most 200 constructor nodes in total; once a value reaches that size, the remaining recursive positions are cut off the same way.
- **Invariants are not respected.** A generator knows the type, not your intentions: an `Account` may have a negative balance. Constrain inputs with `requires` on the property.
- **Implementation.** Generators are built from fast-check arbitraries, and their shrinking is fast-check's. fast-check's behaviour is the reference for which counterexample a shrink reaches.

---

## 9. Built-in library

Built-ins are called as methods: `xs.len()`. User functions are always called by name: `transfer(a, b, n)`. Calling a user function with method syntax is an error, whose fix shows the call by name [E203]. Signatures below use `T`, `K`, `V`, `A` and `U` for the built-in type parameters, and `|T| -> U` for a function argument.

### 9.1 `Int`, `String`, `Bool`

| Method | Type | Notes |
|---|---|---|
| `n.to_string()` | `String` | Decimal |
| `n.abs()`, `n.min(m)`, `n.max(m)` | `Int` | |
| `s.len()` | `Int` | Code points |
| `s.is_empty()` | `Bool` | |
| `s.contains(t)`, `s.starts_with(t)`, `s.ends_with(t)` | `Bool` | |
| `s.split(sep)` | `List<String>` | `sep` must not be empty [P006] |
| `s.lines()` | `List<String>` | Splits on `\n`. No trailing empty line |
| `s.trim()`, `s.to_upper()`, `s.to_lower()` | `String` | |
| `s.chars()` | `List<String>` | One code point per element |
| `s.slice(a, b)` | `String` | Code points `[a, b)`. Panics if out of range [P001] |
| `s.replace(from, to)` | `String` | Replaces every occurrence |
| `s.to_int()` | `Option<Int>` | Optional `-`, then decimal digits |
| `format(template, args...)` | `String` | Function, not a method. See below |

`format`'s first argument must be a string literal. Each `{}` in it is replaced by the display form (§5.5) of the next argument. `{{` and `}}` are literal braces. The number of `{}` must equal the number of further arguments [E311].

### 9.2 `Option` and `Result`

| Method | Type |
|---|---|
| `o.is_some()`, `o.is_none()` | `Bool` |
| `o.unwrap()` | `T`. Panics on `None` [P002] |
| `o.unwrap_or(d)` | `T` |
| `r.is_ok()`, `r.is_err()` | `Bool` |
| `r.unwrap()` | `T`. Panics on `Err` [P002] |
| `r.unwrap_or(d)` | `T` |
| `r.map_err(\|E\| -> F)` | `Result<T, F>` |
| `r.ok()` | `Option<T>` |

### 9.3 `List<T>`

| Method | Type | Notes |
|---|---|---|
| `xs.len()`, `xs.is_empty()` | `Int`, `Bool` | |
| `xs[i]` | `T` | Panics if `i` is out of range [P001] |
| `xs.get(i)` | `Option<T>` | Total alternative to `xs[i]` |
| `xs.first()`, `xs.last()` | `Option<T>` | |
| `xs.push(x)` | `List<T>` | New list with `x` appended |
| `xs.set(i, x)` | `List<T>` | New list. Panics if out of range [P001] |
| `xs.concat(ys)` | `List<T>` | |
| `xs.take(n)`, `xs.drop(n)` | `List<T>` | First or all but the first `n`. Saturates at the length. Panics if `n < 0` [P006] |
| `xs.reverse()` | `List<T>` | |
| `xs.contains(x)` | `Bool` | Uses `==` |
| `xs.map(\|T\| -> U)` | `List<U>` | |
| `xs.filter(\|T\| -> Bool)` | `List<T>` | |
| `xs.fold(init, \|A, T\| -> A)` | `A` | `A` is the expected type if there is one, otherwise init's type [E302] |
| `xs.any(\|T\| -> Bool)`, `xs.all(\|T\| -> Bool)` | `Bool` | |
| `xs.find(\|T\| -> Bool)` | `Option<T>` | First match |
| `xs.enumerate()` | `List<(Int, T)>` | |
| `xs.zip(ys)` | `List<(T, U)>` | Length of the shorter list |
| `xs.sort()` | `List<T>` | `T` is `Int` or `String` [E314] |
| `xs.sort_by(\|T\| -> K)` | `List<T>` | Stable. `K` is `Int` or `String` |
| `xs.is_sorted()` | `Bool` | Non-decreasing. `T` is `Int` or `String` |
| `xs.is_permutation_of(ys)` | `Bool` | Same elements with the same counts |
| `xs.sum()`, `xs.min()`, `xs.max()` | `Int`, `Option<Int>`, `Option<Int>` | `T` is `Int` |
| `xs.join(sep)` | `String` | `T` is `String` |

`a..b` is the list `[a, a+1, ..., b-1]`. It is empty when `b <= a`.

### 9.4 `Map<K, V>`

| Method | Type | Notes |
|---|---|---|
| `Map.new()` | `Map<K, V>` | Needs an expected type [E302] |
| `m.len()`, `m.is_empty()` | `Int`, `Bool` | |
| `m.get(k)` | `Option<V>` | There is no `m[k]` |
| `m.contains_key(k)` | `Bool` | |
| `m.insert(k, v)` | `Map<K, V>` | New map. Replaces an existing key |
| `m.remove(k)` | `Map<K, V>` | New map |
| `m.keys()`, `m.values()` | `List<K>`, `List<V>` | Ascending key order |
| `m.entries()` | `List<(K, V)>` | Ascending key order |

### 9.5 `main`

`keel run` calls `fn main()` or `fn main(args: List<String>)`. The return type must be `()` or `Result<(), E>` for any `E` [E315]. If `main` returns `Err(e)`, `keel run` prints `e` in display form and exits with status 1.

---

## 10. Canonical formatting

Every program has exactly one canonical text. `keel fmt` rewrites files into it. `keel check` reports any non-canonical file as warning [W801], with a fix that replaces the file with its canonical text. A file is canonical when `text == fmt(parse(text))`. The rules:

1. **Layout.**
   - Two-space indentation, spaces only.
   - LF line endings, no trailing whitespace, and exactly one newline at end of file.
   - The maximum line width is 80 columns.
2. **Blank lines.**
   - Exactly one blank line between top-level items.
   - Inside a block, blank lines between statements are kept, but collapsed to at most one.
   - No blank line directly after `{` or before `}`.
3. **Always one item per line.** Struct and enum declarations, `match` arms and block contents always put one item per line, each field, variant and arm ending in `,`. A variant's own field list follows rule 6: `InsufficientFunds { needed: Int, available: Int },`.
4. **Blocks are never on one line.** Every block with contents spans lines, including `if` and `else` branches. An empty block is `{}`. `} else {` and `} else if c {` stay on one line.
5. **Function headers.**
   - With no clauses, and if `fn name(params) -> T {` fits, the header is one line.
   - Otherwise:
     - The return type goes on its own line as `  -> T`, unless `fn name(params) -> T` fits on the first line.
     - Each clause goes on its own line, indented two spaces.
     - `{` goes alone at column 1.
   - `-> ()` is never written.
   - If `fn name(params)` alone doesn't fit, the parameters go one per line, with trailing commas.
   - `property` headers follow the same rules.
6. **Lists that fit stay on one line.** Arguments, parameters, list elements, tuple elements, struct literal fields, field patterns and effect labels are flat when they fit: no trailing comma, a space after each comma, and spaces inside braces as in `Account { id: 1 }` and `effects { fs.read }`.
   - If a list doesn't fit, each item goes on its own line, indented one level, with a trailing comma, and the closing bracket goes on its own line.
   - A list with exactly one item that is itself bracketed (a tuple, list, call or struct literal) hugs it: `Ok((` … `))`, as in §1.
   - The outermost list that doesn't fit is broken first.
7. **Long binary expressions** break before the operator of the lowest-precedence chain. This happens before any bracketed list inside the operands is broken (rule 6). Each continuation line starts with the operator, indented one level from the line where the expression starts.
8. **Long method chains.** A chain of two or more method calls that doesn't fit puts each `.method(...)` on its own line, indented one level.
9. **Spacing.**
   - One space around binary operators, `=`, `->`, `=>` and `|...|` bodies.
   - No space before `,`, `;`, `:` or `?`, and one space after `,` and `:`.
   - No space inside `()` or `[]`, and none after unary operators.
10. **Parentheses.**
    - Parentheses around a whole `if` condition, `match` scrutinee or contract clause are removed, unless they are needed for a struct literal (§3.4).
    - **[LM]** The same applies to a `while` condition.
    - Other parentheses are kept as written.
11. **Comments.**
    - `//` is followed by one space.
    - A comment on its own line is attached to the next item, statement, field or arm. Blank lines before a comment follow rule 2. A file's leading comment block, followed by one blank line, is kept as written.
    - A comment at the end of a line stays there, after one space.
12. **Order.** Items, fields and arms keep the order in which they were written. Clause order is fixed by the grammar (§3.2).

Non-canonical formatting is a warning, not an error. `keel test` and `keel run` still run.

---

## 11. Tools and diagnostics

### 11.1 Commands

| Command | Does |
|---|---|
| `keel check [--json]` | Parses, type-checks, checks effects, exhaustiveness, edition and format. Exit status 0 if there are no errors, 1 if there are errors, 2 if the tool itself failed |
| `keel fmt [--check]` | Rewrites files to canonical form. With `--check`, it only reports |
| `keel test [--json] [--seed S] [--runs N] [--fuel N] [--only NAME] [--no-implicit]` | Runs `keel check`, then every example, property and implicit contract property (§7.3). Exit status 0 if all pass |
| `keel run [args...]` | Runs `main` (§9.5) |

All commands work from source and the command line alone. There is no language server, and none is needed.

### 11.2 `keel check --json`

`--json` writes one JSON object to standard output:

```json
{
  "tool": "keel check",
  "spec": "keel-lite-0",
  "edition": "values-only",
  "ok": false,
  "diagnostics": [
    {
      "code": "E501",
      "severity": "error",
      "message": "fs.append needs the effect `fs.append`, which `record_transfer` does not declare",
      "file": "src/bank.keel",
      "span": { "start": { "line": 26, "col": 3 }, "end": { "line": 26, "col": 12 } },
      "spec": "§6.2",
      "fix": {
        "description": "declare the effect",
        "edits": [
          {
            "file": "src/bank.keel",
            "span": { "start": { "line": 25, "col": 1 }, "end": { "line": 25, "col": 1 } },
            "insert": "  effects { fs.append }\n"
          }
        ]
      },
      "related": [
        { "message": "`record_transfer` is declared here", "file": "src/bank.keel", "line": 23 }
      ]
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `code` | A stable code from §12. Never reused for a different error |
| `severity` | `error` or `warning` |
| `message` | One sentence, with names and types filled in |
| `span` | 1-based lines and columns (code points). `end` is exclusive |
| `spec` | The section of this document that the rule comes from |
| `fix` | Optional. Text edits that resolve the diagnostic if applied as given. Present only when there is exactly one sensible fix |
| `related` | Optional. Other locations that explain the error |

The format may change to the one experiment G selects (keel/02-roadmap.md stage 1). The codes will not change.

### 11.3 `keel test --json`

`keel test --json` writes the check result, then a `results` array. Each element has:

- `kind`: `example`, `property` or `implicit`
- `name` and `file`/`line`
- `status`: `pass`, `fail` or `gave_up`
- `code`: a T code. For an example that panics, the P code instead
- for an implicit property, `line` is the line of the `ensures` clause that failed
- for a failure, `counterexample` (argument values in display form), `seed`, `case`, `left` and `right` (for `==` examples), and `panic`, which holds `code`, `message`, `location` and `stack` (a list of function names and lines)

---

## 12. Error codes

### 12.1 Syntax (E0xx)

| Code | Meaning | Fix offered |
|---|---|---|
| E001 | Unexpected token. The message lists the expected tokens | — |
| E002 | Unterminated string | — |
| E003 | Character not allowed in source | — |
| E004 | Invalid escape in a string | — |
| E005 | Missing `;` after a statement | Insert `;` |
| E006 | Tuple with one element: `(e,)` | Remove the comma |
| E007 | Chained comparison: `a < b < c` | `a < b && b < c` |
| E008 | Struct or variant literal in a condition, scrutinee or contract without parentheses | Wrap it in `( )` |
| E009 | Clauses out of order. Reported at the first clause that is out of place | Reorder to `requires`, `ensures`, `effects` |

### 12.2 Constructs from other languages (E1xx)

These report code written as if Keel-lite were TypeScript, Rust or another familiar language.

| Code | Written | Use instead |
|---|---|---|
| E101 | `class`, `interface`, `trait`, `impl`, or a method definition | `struct` or `enum`, plus free functions |
| E102 | `try`, `catch`, `throw` | `Result` and `?` (§5.7) |
| E103 | `+=`, `-=`, `*=`, `/=`, `%=` | `x = x + 1;` **[LM]** |
| E103 | `+=`, `-=`, `*=`, `/=`, `%=` | A new `let` binding **[VO]** |
| E104 | Assignment to a field: `a.f = v` | `a = S { f: v, ..a };` **[LM]** |
| E104 | Assignment to a field: `a.f = v` | `let a2 = S { f: v, ..a };` **[VO]** |
| E105 | Assignment to an element: `xs[i] = v` | `xs = xs.set(i, v);` **[LM]** |
| E105 | Assignment to an element: `xs[i] = v` | `let ys = xs.set(i, v);` **[VO]** |
| E106 | `++` or `--` | `i = i + 1;` **[LM]** |
| E106 | `++` or `--` | Pass `i + 1` to a recursive call **[VO]** |
| E107 | `null`, `nil`, `undefined` | `Option`: `None` |
| E108 | `const`, `mut`, `let mut` | `let`, or `var` for a reassigned local **[LM]** |
| E108 | `const`, `mut`, `let mut` | `let` **[VO]** |
| E109 | `async`, `await`, `import`, `export`, `pub`, `new`, `function`, `type` | Remove the keyword. There are no modules, visibility or async |
| E110 | Arrow function `(x) => e` or `x => e` | `\|x\| e` |
| E111 | Floating-point literal | `Int` only |
| E112 | Template string or `${...}` | `format("{}", x)` |
| E113 | `::` path separator | `.` |
| E114 | Generic parameters on a user `fn`, `struct` or `enum` | A concrete type |
| E115 | `loop` | `while true { ... }` **[LM]** |
| E115 | `loop` | Recursion **[VO]** |
| E116 | Conditional `c ? a : b` | `if c { a } else { b }` |
| E117 | `as` cast | `n.to_string()`, `s.to_int()` |
| E118 | `===` or `!==` | `==` or `!=` |
| E119 | Function type in a signature or field: `fn(Int) -> Int` | A built-in method taking a lambda, or a named function |
| E120 | Lambda outside a built-in method's argument | Name the function, or inline the code |
| E121 | C-style `for (i = 0; i < n; i++)` | `for i in 0..n { ... }` **[LM]** |
| E121 | C-style `for (i = 0; i < n; i++)` | Recursion, or `(0..n).fold(...)` **[VO]** |
| E122 | Macro call `name!(...)`, such as `println!`, `vec!`, `assert!` | `console.print(format(...))`, `[...]`, `ensures` or `example` |
| E123 | Block comment `/* */` | `//` |
| E124 | `if` without braces | `if c { ... }` |

### 12.3 Names (E2xx)

| Code | Meaning |
|---|---|
| E201 | Unknown variable or function (with "did you mean") |
| E202 | Unknown type |
| E203 | Unknown field or method for this type. If a user function of that name exists, the fix shows the call by name |
| E204 | Duplicate definition of a function, type, variant, field or property |
| E205 | Name already in scope (§5.2). Keel-lite has no shadowing, so the fix is to rename |
| E206 | Wrong number of arguments |
| E207 | Unknown enum variant |
| E208 | Struct literal is missing a field, repeats a field or names an unknown field. Also `..base` not last, or used in a variant |
| E209 | A reserved name is used as a binding or definition |
| E210 | `result` used outside `ensures` |
| E211 | A type name is not `UpperCamel`, or a value name is not lower-case |

### 12.4 Types (E3xx)

| Code | Meaning |
|---|---|
| E301 | Type mismatch: expected X, found Y |
| E302 | Type cannot be inferred (`[]`, `None`, `Ok`, `Err`, `Map.new()`, `fold`'s accumulator). The fix suggests an annotation |
| E303 | `?` applied to a non-`Result`/`Option`, or its error type differs from the function's. The fix suggests `.map_err` |
| E304 | `?` in a function that doesn't return `Result` or `Option` |
| E305 | Arithmetic or `+` on the wrong types, such as `String + Int`. The fix suggests `format` |
| E306 | Condition is not `Bool` |
| E307 | Ordering comparison on a type other than `Int` or `String` |
| E308 | Map key type is not `Int` or `String` |
| E309 | Recursive type with no finite values, or recursion outside an enum, `List`, `Map` or `Option`. Reported at the type's declaration |
| E310 | `if` without `else` used as a non-unit value |
| E311 | `format` template not a literal, or the placeholder count differs from the argument count |
| E312 | Body has no tail expression but the return type isn't `()` |
| E313 | Tuple index out of range |
| E314 | `sort`, `is_sorted`, `min`, `max` or `sum` on an unsupported element type |
| E315 | `main` has the wrong signature |

### 12.5 Patterns (E4xx)

| Code | Meaning |
|---|---|
| E401 | Non-exhaustive `match`. The message names a missing value, and the fix adds an arm |
| E402 | Pattern doesn't fit the scrutinee's type |
| E403 | Refutable pattern where an irrefutable one is needed: `let`, lambda parameters **[VO]** |
| E403 | Refutable pattern where an irrefutable one is needed: `let`, lambda parameters, `for` **[LM]** |
| E404 | The same name is bound twice in one pattern |
| W401 | Unreachable arm (warning) |

### 12.6 Effects (E5xx)

| Code | Meaning |
|---|---|
| E501 | Operation needs an effect the function does not declare. The fix adds it |
| E502 | Calls a function whose effects are not all declared. The fix adds the missing labels |
| E503 | Effect in a context that must be pure: lambda, contract, guard, or an example or property without `effects` |
| E504 | Unknown effect label |
| E505 | Label listed twice |
| W501 | Declared effect is never needed (warning). The fix removes it |

### 12.7 Contracts and tests (E6xx)

| Code | Meaning |
|---|---|
| E601 | Contract clause is not `Bool` |
| E602 | `?` or `return` inside a lambda, contract, example or property **[VO]** |
| E602 | `?` or `return` inside a lambda, contract, example or property **[LM]** |
| E603 | **[LM]** `var`, assignment or loop inside a contract |
| E604 | Example or property body is not `Bool` |
| E605 | A property has no parameters. The fix suggests `example` instead |

### 12.8 Edition rules (E7xx)

<!-- begin VO -->
| Code | Meaning |
|---|---|
| E701 | **[VO]** `var` is not available in this edition. Use `let`, and pass changing values as parameters of a recursive function |
| E702 | **[VO]** Assignment is not available in this edition. Bind a new name with `let` |
| E703 | **[VO]** `while` and `for` are not available in this edition. Use recursion, or `map`, `filter` or `fold` |
| E704 | **[VO]** `break` and `continue` are not available in this edition |
<!-- end VO -->
<!-- begin LM -->
| Code | Meaning |
|---|---|
| E705 | **[LM]** `break` or `continue` outside a loop, or inside a lambda |
| E706 | **[LM]** Assignment to a `let` binding. The fix declares it with `var` |
| E707 | **[LM]** A lambda mentions a `var`. The fix copies it into a `let` first |
| E708 | **[LM]** Assignment to a parameter. The fix copies it into a `var` first |
<!-- end LM -->

### 12.9 Format (W8xx)

| Code | Meaning |
|---|---|
| W801 | File is not in canonical format (§10). The span is the first line that differs. The fix replaces the file with `keel fmt` output |
| W802 | Lower-case identifier is not `snake_case`. The fix renames it |

### 12.10 Runtime and tests (P, T)

Panics P001–P006, P101 and P102 are listed in §5.10.

| Code | Meaning |
|---|---|
| T001 | Example evaluated to `false`. For `==` and `!=`, both sides are reported |
| T002 | Property failed. The report gives the shrunk counterexample, seed and case |
| T003 | Property gave up: too many cases discarded by `requires` |
| T004 | Implicit contract property failed (§7.3) |

---

<!-- begin SRC -->
## Appendix A. What differs between the editions

| | Values only | Local mutation |
|---|---|---|
| `let`, `if`, `match`, `return`, recursion | yes | yes |
| `var`, `x = e` | no [E701, E702] | yes |
| `while`, `for`, `break`, `continue` | no [E703, E704] | yes |
| Lambdas may mention a `var` | n/a | no [E707] |
| Contracts | values only | values only [E603] |
| Self tail calls in constant stack | yes | yes |
| Fuel counts loop iterations | n/a | yes |

The two editions are generated from one source file. Lines tagged `[LM]` or `[VO]`, and blocks between `begin`/`end` comments, belong to one edition only. `keel/spec/make-editions.sh` writes both editions without the tags.
<!-- end SRC -->
