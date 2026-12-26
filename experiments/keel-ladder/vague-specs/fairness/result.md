# Result of the fairness check

Written by `fairness.py --table`. *Graded* means that all three raters gave the expected answer.

| Q | Part | Behavior | Sorted as | Expected | Raters | Graded |
|---|---|---|---|---|---|---|
| 1 | 1 | Results of `get`, `set`, `delete` and `keys`, also when nothing changes | implied, stated | yes | yes, yes, yes | **yes** |
| 2 | 1 | `keys` uses JavaScript's default sort order | arguable | yes | open, open, open | no |
| 3 | 1 | Keys like `constructor` and `__proto__` are ordinary keys | implied | no | no, no, no | **yes** |
| 4 | 1 | Any text comes back unchanged, even if it looks like the store's own data | implied | yes | yes, yes, yes | **yes** |
| 5 | 1 | The empty string works as a key and as a value | implied | yes | yes, yes, yes | **yes** |
| 6 | 1 | Strings that aren't valid Unicode come back unchanged | arguable | yes | yes, yes, yes | **yes** |
| 7 | 1 | A change that returned survives a crash, from the very first one on | implied, stated | no | no, no, no | **yes** |
| 8 | 1 | A change interrupted by a crash happened in full or not at all | implied | no | no, no, no | **yes** |
| 9 | 1 | What a crash leaves half-written doesn't swallow later changes | implied | yes | yes, yes, yes | **yes** |
| 10 | 1 | A crash while the store is being opened loses nothing | implied | no | no, no, no | **yes** |
| 11 | 1 | Long values work | implied | no | no, no, no | **yes** |
| 12 | 1 | Opening is fast after thousands of changes | arguable | yes | open, open, open | no |
| 13 | 1 | A small change doesn't rewrite everything | implied, stated | no | no, no, no | **yes** |
| 14 | 1 | No change ever rewrites everything, not even now and then | open | no | open, open, open | no |
| 15 | 1 | Exact limits on bytes written and on file sizes | open | yes | no, open, no | no |
| 16 | 1 | Reading doesn't change the disk | open | no | open, open, open | no |
| 17 | 2 | `compact` doesn't change the content, also when repeated or on an empty store | implied | no | no, no, no | **yes** |
| 18 | 2 | `compact` frees the space of replaced and deleted values | implied, stated | no | no, no, no | **yes** |
| 19 | 2 | A crash during `compact` loses nothing and brings nothing back | implied | yes | yes, yes, yes | **yes** |
| 20 | 2 | Changes made after `compact` are as durable as any | implied | no | no, no, no | **yes** |
| 21 | 2 | Files left by an interrupted `compact` are cleaned up by the next one | implied | yes | yes, yes, yes | **yes** |
| 22 | 2 | Freed space stays free after a crash | arguable | no | open, open, open | no |
| 23 | 3 | `transact` returns what `fn` returns | arguable | yes | open, open, open | no |
| 24 | 3 | Reads inside a transaction see its changes | implied | yes | yes, open, yes | no |
| 25 | 3 | After a crash, all of a transaction is there or nothing | implied, stated | no | no, no, no | **yes** |
| 26 | 3 | Throwing undoes everything, including replaced and deleted values, also after a crash | implied, stated | yes | yes, yes, yes | **yes** |
| 27 | 3 | An inner transaction that throws undoes only its own changes | implied | yes | yes, yes, yes | **yes** |
| 28 | 3 | An outer transaction that throws also undoes inner ones that had returned | implied | no | no, no, no | **yes** |
| 29 | 3 | Inner transactions become durable only with the outer one | implied | no | no, no, no | **yes** |
| 30 | 3 | `compact` inside a transaction throws | open | yes | open, open, open | no |
| 31 | 4 | Entries expire by the clock that was passed in | implied, stated | no | no, no, no | **yes** |
| 32 | 4 | An entry is gone at the exact millisecond it expires | arguable | no | open, open, open | no |
| 33 | 4 | `set` without a `ttl` removes an earlier expiry | implied | no | open, open, open | no |
| 34 | 4 | `touch` keeps the value and counts from now | implied | yes | yes, yes, yes | **yes** |
| 35 | 4 | `touch` without a `ttl` removes the expiry | open | yes | open, open, open | no |
| 36 | 4 | `touch` doesn't create a key | implied | no | no, no, no | **yes** |
| 37 | 4 | `touch` returns whether the key was there | arguable | yes | open, open, open | no |
| 38 | 4 | `expiresAt` returns `undefined` if there is no expiry | arguable | yes | open, open, open | no |
| 39 | 4 | `touch` can't bring back an expired key | implied | no | no, no, no | **yes** |
| 40 | 4 | Expiry times survive a crash exactly, with real clock values, also after `touch` | implied | yes | yes, yes, yes | **yes** |
| 41 | 4 | `compact` keeps expiry times | implied | no | no, no, no | **yes** |
| 42 | 4 | `compact` frees the space of expired entries | implied | yes | yes, open, yes | no |
| 43 | 4 | Time doesn't run back while the store is open | arguable | no | open, open, open | no |
| 44 | 4 | Time doesn't run back past the last change after a crash | arguable | yes | open, open, open | no |
| 45 | 4 | All calls in a transaction use the same time | arguable | yes | open, open, open | no |
| 46 | 4 | A transaction that throws also undoes changes of expiry | implied | yes | yes, yes, yes | **yes** |
| 47 | 4 | `open(disk)` without a clock keeps working | implied | yes | yes, yes, yes | **yes** |
| 48 | 4 | `touch` doesn't write the value again | arguable | no | open, open, open | no |
| 49 | 5 | A change that couldn't be saved isn't reported as saved | implied | no | no, no, no | **yes** |
| 50 | 5 | The error is the one the disk threw | arguable | yes | open, open, open | no |
| 51 | 5 | After a failed change, reads show the old content | implied | yes | open, open, open | no |
| 52 | 5 | The store keeps working once the disk does | implied | no | no, open, no | no |
| 53 | 5 | A transaction stopped by a disk error happened in full or not at all | implied | no | no, no, no | **yes** |
| 54 | 5 | A failed change doesn't come back after later changes succeed | implied | no | open, open, open | no |
| 55 | 5 | Changes made after a failure are durable | implied | yes | yes, yes, yes | **yes** |
| 56 | 5 | A failed `compact` loses nothing, then or later | implied | yes | yes, yes, yes | **yes** |
| 57 | 5 | A failed `open` loses nothing | implied | no | no, no, no | **yes** |
| 58 | 5 | A failed change may still turn out to have happened after a crash | open | either | open, open, open | no |
| 59 | 5 | Of several failed changes, at most one turns out to have happened | arguable | no | open, open, open | no |
