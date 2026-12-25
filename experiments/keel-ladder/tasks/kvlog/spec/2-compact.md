## 4. Compaction

`compact(): void` frees the space taken by old data. It doesn't change what the store contains.

When `compact` returns, the sizes of all files on the disk add up to at most 200 bytes, plus 100 bytes for each key in the store, plus 8 bytes for each UTF-16 code unit of those keys and their values. Files left behind by earlier crashes count too. This also holds after any crash that follows, until the next call that changes the disk.

The guarantees of section 3 hold for `compact` too: a crash at any point during it changes nothing about the content of the store. The limit on appended bytes in section 3 doesn't apply to `compact`, but it still applies to every `set` and `delete`, so the store can't compact during those.
