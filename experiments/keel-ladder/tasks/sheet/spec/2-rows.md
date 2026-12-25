## 4. Inserting and deleting rows and columns

| Command | Effect | Prints |
|---|---|---|
| `INSERT ROW n [count]` | Inserts `count` empty rows before row `n` | `OK` |
| `INSERT COL c [count]` | Inserts `count` empty columns before column `c` | `OK` |
| `DELETE ROW n [count]` | Deletes `count` rows, starting with row `n` | `OK` |
| `DELETE COL c [count]` | Deletes `count` columns, starting with column `c` | `OK` |

`count` is 1 if it isn't given. `n` and `count` are at least 1 and written as digits without leading zeros, and `c` is one letter. All the rows or columns from the first to the last one named by the command must be on the sheet: `n + count - 1` can be at most 99, and columns work the same way. Otherwise the command is malformed (`ERR command`). `ROW` and `COL` may be upper or lower case.

The rest of this section describes rows. Columns work the same way.

### 4.1 Cells

The sheet always has 99 rows.

- **Insert:** the cells in row `n` and below move down by `count`. If that would push a cell that isn't empty off the sheet, the command prints `ERR full` and changes nothing.
- **Delete:** the cells in the deleted rows are gone. The cells below them move up by `count`.

### 4.2 References

Formulas everywhere on the sheet are updated so that they keep referring to the same cells. This includes formulas in cells that moved.

**A reference to a cell:**

- It follows the cell to its new row.
- If the cell was deleted, or was an empty cell pushed off the sheet, the reference becomes `#REF!`.

**A range:**

- **Insert:** the first and last row of the range each move down if they are in row `n` or below. So rows inserted inside a range make it larger. Rows inserted just before its first row move it, and rows inserted just after its last row leave it alone. If the last row would be off the sheet, it becomes 99. If the first row would be off the sheet too, the whole range becomes `#REF!`.
- **Delete:** the range keeps the rows that weren't deleted. If all of its rows were deleted, the whole range becomes `#REF!`.

A range that becomes `#REF!` is replaced as a whole: `=SUM(A1:A3,B1)` becomes `=SUM(#REF!,B1)`. Everything else in the formula stays as it is.
