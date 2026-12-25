## 7. Disk errors

### 7.1 What can fail

`append`, `truncate`, `sync`, `rename`, `remove` and `syncNames` can throw an error at any time, for example because the disk is full. Later operations may work again.

- An `append` that throws may have added the first few of its bytes: possibly none, possibly all. If the file didn't exist, it may have been created.
- A `sync` that throws makes nothing durable. The bytes appended to the file since its last successful `sync` are lost for good: they can still be read, but a later `sync` that succeeds doesn't make them durable, and any of them can come back with a different value after the next crash. Bytes appended after the failed `sync` aren't affected, and neither are truncations: the next `sync` that succeeds makes those durable. To save lost bytes, truncate them away and append them again.
- The other operations do nothing if they throw.

### 7.2 What the store does

If a disk operation throws during a call, the call throws that same error. If several do, it throws any one of them. In a transaction, the outermost `transact` throws it, whatever `fn` does. Then:

- **The store goes on as if the call hadn't been made,** and stays usable. Reads show the content from before the call, and later calls work if the disk does. For a transaction, that means none of its changes. Values that `clock` returned still count (6.1).
- **After a crash, the failed call may turn out to have happened.** This is only possible until the next change (6.1) returns normally. If the program crashes before that, the store afterwards has either none of the calls that failed since the last change that returned, or exactly one of them, in full. A call that was running when the program crashed counts as one of the failed ones.
- **Once a later change has returned normally,** the failed calls are gone for good, and all the guarantees of the other sections hold again, including the limit in section 4 after a `compact`.

The limits on appended bytes don't apply to a call in which a disk operation throws, or to the next change that returns after it without a crash in between.

`open` can fail too, with the same error. Nothing that was in the store is lost by that. It is then only called again after a crash, like any other `open` (2.2).
