# kvlog: specification

`kvlog` is a small key-value store that keeps its data on a disk and survives crashes.

`src/store.ts` exports `open(disk: Disk): Store`. All reading and writing goes through the `Disk` object it is given (`src/disk.ts`). The store never touches real files. Everything is synchronous.

How the data is laid out on the disk, in how many files and under which names, is up to the implementation. The disk is empty the first time, and only the store uses it.

## 1. The store

| Method | Effect |
|---|---|
| `get(key: string): string \| undefined` | The value of the key, or `undefined` if the key isn't in the store |
| `set(key: string, value: string): void` | Adds the key, or replaces its value |
| `delete(key: string): boolean` | Removes the key. Returns whether it was in the store. If it wasn't, nothing changes |
| `keys(): string[]` | All keys, in the order of JavaScript's default `sort()` |

Keys and values can be any JavaScript strings, including the empty string, control characters and unpaired surrogates. They come back exactly as they were given.

A script can make thousands of calls, and opening a store with thousands of changes behind it takes at most a second or two.

## 2. The disk

### 2.1 Operations

| Method | Effect |
|---|---|
| `list(): string[]` | The names of all files, in no particular order |
| `read(name): Uint8Array` | The whole content of a file |
| `append(name, data: Uint8Array): void` | Adds bytes at the end of a file. Creates the file if it doesn't exist |
| `truncate(name, length): void` | Cuts a file down to its first `length` bytes |
| `sync(name): void` | Makes the content of a file durable |
| `rename(from, to): void` | Renames a file. If `to` exists, it is replaced |
| `remove(name): void` | Removes a file |
| `syncNames(): void` | Makes the list of names durable: files created, renamed and removed so far |

`read`, `truncate`, `sync`, `rename` and `remove` throw if the file doesn't exist.

### 2.2 Crashes

The program can crash before or after any disk operation. After a crash, the disk holds everything that is durable, and possibly some of what was done since:

- **Names.** Creating, renaming and removing files are changes to the list of names. Of the changes made since the last `syncNames()`, the first few survive, in the order they were made: possibly none, possibly all. `sync(name)` doesn't make a name durable, and `syncNames()` doesn't make content durable.
- **Content.** Appending and truncating are changes to the content of a file. Of the changes made since the file's last `sync`, the first few survive, in the order they were made: possibly none, possibly all. The last append that survives may survive only in part, as its first few bytes. Also, any byte appended since the last `sync` can come back with a different value.
- **Files are independent** of each other and of the list of names. Content belongs to the file, not to its name, so it stays with the file when it is renamed.

`open` is only ever called on an empty disk or after a crash. Ending the program normally counts as a crash. Whatever survived a crash is durable from then on. The program can also crash during `open`.

## 3. Guarantees

- **Durable.** When `set` or `delete` returns, its effect survives any crash.
- **Atomic.** If the program crashes during a call, the store afterwards has either everything the call does or nothing of it.
- **Repeatable.** Both hold for any number of crashes, one after another.
- **Economical.** One call of `set` or `delete` appends at most 200 bytes, plus 8 bytes for each UTF-16 code unit of the key and value it was given. `get` and `keys` don't change the disk.
