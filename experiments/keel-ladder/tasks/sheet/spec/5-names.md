## 7. Names

### 7.1 Defining names

A name stands for a cell or a range.

| Command | Effect | Prints |
|---|---|---|
| `NAME name target` | Makes `name` stand for `target`, a cell or a range. If the name already exists, its old target is replaced | `OK` |
| `UNNAME name` | Removes the name | `OK` |
| `NAMES` | | One line for each name, such as `TOTAL = A1:B3`, in ASCII order of the upper-case names. If there are none, one line: `(no names)` |

A name is a letter followed by any number of letters, digits and underscores. Upper and lower case are the same, and names are printed in upper case. Two kinds of word can't be names:

- one or more letters followed by one or more digits and nothing else, such as `A1`, `Q100` or `TAX2024`, whether or not it is a cell on the sheet
- the name of a function

`NAME` with a word that isn't a valid name, and `UNNAME` with any word that isn't an existing name, print `ERR name` and change nothing. If the number of arguments is wrong or the target is malformed, the line is `ERR command`, whatever the name is.

A range target is kept with its corners in order (2.2), and `A1:A1` is a range.

### 7.2 Names in formulas

In the grammar of 2.1, a name can be used as a `reference`. This changes one earlier rule: a word that is a valid name no longer makes a formula invalid, even if the name hasn't been defined. A word that can't be a name is still invalid, and so is a name followed by `(` or used as a corner of a range.

A formula keeps the name itself, not its target, and prints it in upper case. Its value always uses the current target, so defining, redefining or removing a name changes the values of formulas that use it.

- **A name for a cell** behaves exactly like that cell's name, including in 3.3 and 3.4.
- **A name for a range**, given as a whole argument of `SUM`, `MIN`, `MAX` or `COUNT`, behaves exactly like that range. Used anywhere else, including in parentheses, its value is `#VALUE!`. In both cases the formula refers to every cell of the range (3.4).
- **A name that isn't defined** has the value `#NAME?`, a new error value that behaves like the others.
- **A name whose target is `#REF!`** (7.3) has the value `#REF!`.

### 7.3 Names and the other commands

- **`INSERT`, `DELETE` and `MOVE`** update the targets of names by the same rules as references and ranges in formulas (4.2, 5.3). A target can become `#REF!`. The name then still exists, `NAMES` prints it as `TOTAL = #REF!`, and it can be redefined or removed.
- **`COPY`** never changes names or their targets. A copied formula uses the same names.
- **`NAME` and `UNNAME`** that print `OK` are changes in the sense of 6.1. Undoing, redoing and rolling back restore names and their targets along with the sheet.
