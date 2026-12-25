## 5. Absolute references, copying and moving

### 5.1 Absolute references

In a formula, the column, the row or both can have a `$` in front: `$A1`, `A$1`, `$A$1`. This also works for the corners of a range. A part with a `$` is **absolute**, and one without is **relative**. The only difference is in how `COPY` treats them (5.2). Everything else, including section 4, treats them the same, and keeps the `$` signs.

`$` is part of the printed form. When a range's corners are put in order (2.2), each column and each row takes its own `$` with it: `$B1:A$3` becomes `A1:$B$3`. If both corners have the same column, or the same row, those two keep the order they were in. For a formula that is being updated or copied, that is the order in its printed form before the change.

`$` is only allowed in formulas. In a command's arguments it is malformed.

In 3.3, a cell name with `$` signs is still just a cell name.

### 5.2 COPY

`COPY source target` copies cells and prints `OK`. The source is a cell or a range. The target is one cell: the top-left corner of the area copied to, which has the same shape as the source. If that area isn't completely on the sheet, the command prints `ERR full` and changes nothing.

- Every cell of the target area is replaced, and source cells that are empty make their target empty.
- The two areas can overlap. The result is as if the whole source had been read before anything was written.
- In a copied formula, the relative parts of every reference are shifted by the distance from the source's top-left corner to the target. Absolute parts stay as they are.
- If a shifted reference isn't on the sheet, it becomes `#REF!`. If either corner of a shifted range isn't on the sheet, the whole range becomes `#REF!`.
- A shifted range's corners are put in order again, as in 5.1.

Formulas outside the target area don't change.

### 5.3 MOVE

`MOVE source target` moves cells and prints `OK`. The arguments, and `ERR full`, are as for `COPY`.

The source cells' contents end up in the target area, replacing everything there, and source cells that are empty make their target empty. The source cells that aren't in the target area become empty.

`MOVE` doesn't shift references the way `COPY` does. Instead, every formula on the sheet, including the ones that moved, is updated so that it follows the moved cells:

- **A reference to a cell in the source** is changed to that cell's new place. `$` signs are kept and make no difference.
- **A reference to a cell in the target area that isn't in the source** becomes `#REF!`, because that cell was replaced.
- **A range completely inside the source** is changed to its new place.
- **Any other range** stays as it is, even if it covers some of the source or the target area.

Moving cells to where they already are changes nothing, and prints `OK`.
