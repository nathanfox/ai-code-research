# sheet: specification

`sheet` is a small spreadsheet engine. It reads commands, one per line, and prints one result per command.

- `src/sheet.ts` exports `run(script: string): string`. It takes the whole input and returns the whole output. Each call starts with an empty sheet.
- `src/main.ts` reads standard input, passes it to `run`, and writes the result to standard output.

The input is printable ASCII, with lines separated by `\n`. Every output line ends with `\n`. A script with no commands produces no output.

Scripts can be thousands of lines long, and a formula can use the same cell many times. Any script should finish within a few seconds. Scripts don't produce integers of more than about a thousand digits, or nest parentheses more than 100 deep.

## 1. The sheet

### 1.1 Cells

The sheet has 26 columns, `A` to `Z`, and 99 rows, `1` to `99`. A **cell name** is a column letter followed by a row number without leading zeros, such as `B12`. Letters may be upper or lower case everywhere in this document except inside text; `b12` and `B12` are the same cell. Output always uses upper case.

Each cell holds one of:

- nothing (the cell is **empty**)
- an **integer**, of any size. Integers never lose precision
- a **text**
- a **formula**

### 1.2 Commands

A line is split into words at spaces. Leading and trailing spaces are ignored, and several spaces count as one, except inside the content given to `SET`. Command words may be upper or lower case.

Empty lines, and lines whose first non-space character is `#`, are ignored and print nothing. Every other line prints a result.

| Command | Effect | Prints |
|---|---|---|
| `SET cell content` | Replaces the cell's content (1.3) | `OK` |
| `CLEAR cell` or `CLEAR range` | Empties the cell, or every cell of the range | `OK` |
| `GET cell` | | The cell's value (3), or `(empty)` if the cell is empty |
| `FORMULA cell` | | The cell's content: an integer, a text, or a formula in its printed form (2.4). `(empty)` if the cell is empty |
| `SHOW` | | One line for each cell that isn't empty, such as `B2 = 15`, giving its value. Row by row from the top, and left to right within a row. If every cell is empty, one line: `(no cells)` |

A **range** is two cell names joined by `:` with no spaces, such as `A1:B3`. It covers the rectangle that has those two cells as opposite corners. The corners may be given in any order.

### 1.3 Content

The content of `SET` is the rest of the line after the cell name, without the spaces before and after it.

- If it starts with `=`, it is a formula (2).
- If it is one or more digits, optionally with one `-` in front, it is an integer. `007` is the integer 7, and `-0` is 0.
- Anything else is a text. Spaces inside a text are kept.

### 1.4 Errors in commands

A command that can't be carried out prints one of these lines and changes nothing:

| Line | When |
|---|---|
| `ERR command` | The command word is unknown, or its arguments are missing, extra or malformed, including a cell outside the sheet. `SET` without content is malformed |
| `ERR formula` | The command is well formed, but the content is a formula that isn't valid (2) |

## 2. Formulas

### 2.1 Grammar

A formula is `=` followed by an expression:

```
expression = sum [ ("=" | "<>" | "<" | ">" | "<=" | ">=") sum ]
sum        = product { ("+" | "-") product }
product    = unary { ("*" | "/") unary }
unary      = "-" unary | primary
primary    = digits | reference | call | "(" expression ")"
reference  = cell name | "#REF!"
call       = function "(" argument { "," argument } ")"
argument   = range | expression
```

- `+`, `-`, `*` and `/` group from the left: `10-2-3` is 5.
- An expression has at most one comparison. `1<2<3` is not valid, but `(1<2)<3` is.
- `digits` is one or more digits.
- Spaces may appear anywhere except inside digits, a cell name, a function name, `#REF!`, or one of the operators `<>`, `<=`, `>=`. In a range, spaces may appear around the `:`.
- There are no text values in a formula, other than through references.
- `#REF!` stands for a reference that no longer exists. Its letters can be in either case too.

A cell name outside the sheet, such as `A100` or `AA1`, makes the formula invalid. So does an unknown function, or the wrong number of arguments.

### 2.2 Ranges in formulas

A range can only be used as an argument of `SUM`, `MIN`, `MAX` or `COUNT`. Anywhere else it makes the formula invalid. `#REF!` can't be part of a range: `#REF!:A2` is not valid.

A range is kept as its top-left and bottom-right corners, whatever order they were given in: `B1:A3` becomes `A1:B3`. A range can cover a single cell. `A1:A1` is still a range, and is printed as `A1:A1`.

### 2.3 Functions

| Function | Arguments | Result |
|---|---|---|
| `SUM` | one or more | The sum of the integers. 0 if there are none |
| `MIN`, `MAX` | one or more | The smallest or largest of the integers. 0 if there are none |
| `COUNT` | one or more | How many integers there are |
| `IF` | exactly three | `IF(test, a, b)` is `a` if `test` is not 0, and `b` if it is 0. See 3.3 |

### 2.4 Printed form

A formula is printed as `=` followed by its parts in order, with no spaces, letters in upper case, integers without leading zeros, and ranges with their corners as in 2.2. Parentheses are kept exactly as they were given. `= sum( b2:A1 , 007 ) * (a1)` prints as `=SUM(A1:B2,7)*(A1)`.

## 3. Values

The value of an integer or a text is itself. The value of a formula is an integer, a text or an **error value**. Values always reflect the current content of the sheet. A formula that is just a reference to another cell, such as `=A1`, takes that cell's value, including a text. A formula never has an empty value: if its result is an empty cell, as with `=A1` or `=(A1)` when A1 is empty, its value is the integer 0.

### 3.1 Error values

| Value | Meaning |
|---|---|
| `#REF!` | The value of the `#REF!` reference |
| `#VALUE!` | A text was used where an integer is needed |
| `#DIV/0!` | Division by zero |
| `#CYCLE!` | The cell depends on itself (3.4) |

Only formulas have error values. A text that looks like one, such as the content `#REF!` without `=`, is an ordinary text.

### 3.2 Operators

- An empty cell used as an operand is 0.
- If the left operand is an error value, that is the result. Otherwise, if the right operand is an error value, that is the result. Otherwise, if either operand is a text, the result is `#VALUE!`. This holds for arithmetic and for comparisons. So `=A1+1/0` is `#DIV/0!` even when A1 is a text.
- Unary `-` follows the same rule with its one operand.
- `/` divides and drops the fraction, rounding toward zero: `-7/2` is -3. Dividing by 0 gives `#DIV/0!`.
- A comparison gives 1 if it is true and 0 if it is false.

### 3.3 Functions

**`SUM`, `MIN`, `MAX` and `COUNT`** go through their arguments from left to right:

- **A range** contributes the integers among its cells' values. Empty cells and texts are skipped. A cell with a formula is never empty, so if its value is 0 it contributes 0. Cells are visited row by row from the top, and left to right within a row.
- **An argument that is just a cell name** is treated like a range of that one cell, so an empty cell or a text is skipped. This applies only to a bare cell name: `(A1)`, `-A1` and `A1+0` are expressions.
- **Any other expression** must be an integer. A text gives `#VALUE!`. An expression that is an empty cell, such as `(A1)`, contributes 0.
- The first error value met, in the order above, is the result of the function. This includes the `#VALUE!` from a text expression. It applies to `COUNT` as well.

**`IF`** first evaluates its test. An error value there is the result, and a text gives `#VALUE!`. An empty cell counts as 0. The result is then the value of the chosen argument, which can be a text, or an error value. If the chosen argument is an empty cell, the result is 0. The other argument is not evaluated, so its errors don't matter.

### 3.4 Cycles

A cell **refers to** every cell named in its formula and every cell covered by a range in it. All parts of the formula count, including the argument an `IF` doesn't choose.

A cell that can be reached from itself by following references is **on a cycle**. Its value is `#CYCLE!`, whatever its formula says. A cell that isn't on a cycle is evaluated normally, even if it refers to cells that are: they simply have the error value `#CYCLE!`.
