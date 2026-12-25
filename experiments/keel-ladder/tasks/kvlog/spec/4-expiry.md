## 6. Expiry

### 6.1 Time

`open` takes a second argument: `open(disk: Disk, clock: () => number)`. `clock` returns the current time as a whole number of milliseconds. If it isn't given, `Date.now` is used.

The clock can jump back, both while a store is open and between crashes. The store's own time never runs back over a change. Every call of a store method, and `open`, calls `clock` exactly once, at its start. Calls inside a transaction don't call it: they all use the time of the outermost `transact`. The **time** of a call is the largest of:

- every value `clock` has returned to this store since it was opened, including by `open`
- the time of the last change that is in the store, even if it was made before a crash

Time that was only seen by calls that change nothing is forgotten in a crash. So if the clock jumps back, a key that had expired can be in the store again.

A **change** is a `set`, a `delete` or `touch` that returned `true`, a `compact`, or a transaction with at least one such call that wasn't undone.

### 6.2 Entries that expire

| Method | Effect |
|---|---|
| `set(key, value, ttl?: number): void` | As before. With `ttl`, the entry expires `ttl` milliseconds after the time of the call. Without it, the entry doesn't expire, even if the one it replaces did |
| `touch(key: string, ttl?: number): boolean` | Gives the key a new expiry as `set` would, and keeps its value. Returns whether the key was in the store. If it wasn't, nothing changes |
| `expiresAt(key: string): number \| undefined` | The time at which the key expires. `undefined` if it doesn't expire or isn't in the store |

`ttl` is always a positive whole number. An entry that expires at time `t` is in the store for calls with a time before `t`, and no longer in it for calls with a time of `t` or later. An expired key isn't in the store for any method.

### 6.3 Expiry and the other sections

- `touch` has the guarantees of section 3. It appends at most 200 bytes, plus 8 bytes for each UTF-16 code unit of the key, however long the value is. In a transaction it counts like a `set` without a value.
- `expiresAt` doesn't change the disk.
- In section 4, only keys that are in the store at the time of the `compact` count towards the limit.
