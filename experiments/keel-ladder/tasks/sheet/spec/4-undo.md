## 6. Undo, redo and transactions

### 6.1 Undo and redo

A **change** is a command that can modify the sheet and that printed `OK`: `SET`, `CLEAR`, `INSERT`, `DELETE`, `COPY` or `MOVE`. It counts as a change even if the sheet is the same afterwards, as with clearing an empty cell or moving a cell onto itself. A command that printed an error isn't a change, and neither is one that only prints.

| Command | Effect | Prints |
|---|---|---|
| `UNDO [count]` | Reverses the last `count` changes that haven't been undone | `OK` |
| `REDO [count]` | Makes the last `count` undone changes again, in the order they were first made | `OK` |

`count` is 1 if it isn't given. It is written as digits without leading zeros, and `0` is malformed. If there are fewer than `count` changes to undo or redo, the command prints `ERR undo` or `ERR redo` and changes nothing.

Undoing a change puts the whole sheet back exactly as it was before it, including every formula the change rewrote. Redoing it gives exactly the sheet there was after it.

A new change removes everything that could be redone. `UNDO` and `REDO` are not changes themselves.

### 6.2 Transactions

| Command | Effect | Prints |
|---|---|---|
| `BEGIN` | Starts a transaction | `OK` |
| `COMMIT` | Ends it and keeps its changes | `OK` |
| `ROLLBACK` | Ends it and reverses its changes | `OK` |

- Commands inside a transaction take effect immediately, and later commands see their results.
- After `COMMIT`, all the changes made in the transaction count as one change for `UNDO` and `REDO`. If the transaction made no changes, it is as if it had never happened. In particular, what could be redone before it can still be redone.
- After `ROLLBACK`, everything is as it was at `BEGIN`: the sheet, and what can be undone and redone.
- `BEGIN`, `UNDO` and `REDO` inside a transaction, and `COMMIT` and `ROLLBACK` outside one, print `ERR transaction` and change nothing. The transaction, if there is one, stays open. `UNDO` and `REDO` print this inside a transaction even when there aren't enough changes to undo or redo.
- A command with malformed arguments prints `ERR command`, inside a transaction or not.
- A command that prints an error doesn't end the transaction, and doesn't affect its other changes.
- If the input ends inside a transaction, nothing special happens.
