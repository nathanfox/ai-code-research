## 5. Transactions

`transact<T>(fn: () => T): T` calls `fn` and returns what it returns. The calls that `fn` makes on the store belong to the transaction:

- **Reads see the transaction's own changes.** `get`, `keys` and the result of `delete` reflect the changes made so far.
- **All or nothing.** The changes become durable together, when `transact` returns. If the program crashes before that, the store afterwards has all of them or none.
- **If `fn` throws,** all changes made in the transaction are undone, and `transact` throws the same error.

Transactions can be nested. An inner `transact` that throws undoes only the changes made inside it, including those of transactions inside it that had returned. The outer transaction can catch the error and go on. Changes of an inner `transact` that returns become part of the outer transaction, and are undone if the outer one throws.

Calling `compact` inside a transaction throws an `Error` and changes nothing. If `fn` catches it, the transaction goes on.

A transaction appends at most 200 bytes, plus, for each call of `set` and `delete` made in it, 100 bytes and 8 bytes for each UTF-16 code unit of the key and value given.
