/**
 * The disk a store lives on. All operations are synchronous.
 *
 * What an operation changes isn't durable at first. If the program crashes, the disk afterwards holds
 * everything that is durable, and possibly some of what was done since:
 *
 * - Names. Creating, renaming and removing files change the list of names. Of the changes made since the
 *   last `syncNames`, the first few survive, in the order they were made: possibly none, possibly all.
 * - Content. Appending and truncating change the content of a file. Of the changes made since the file's
 *   last `sync`, the first few survive, in the order they were made: possibly none, possibly all. The last
 *   append that survives may survive only in part, as its first few bytes. Any byte appended since the last
 *   `sync` can also come back with a different value.
 * - Files are independent of each other and of the list of names. Content belongs to the file, not to its
 *   name, so it stays with the file when it is renamed.
 *
 * Whatever survived a crash is durable from then on.
 *
 * `append`, `truncate`, `sync`, `rename`, `remove` and `syncNames` can throw an error at any time, for example
 * because the disk is full. Later operations may work again. What a failed operation leaves behind:
 *
 * - An `append` that throws may have added the first few of its bytes: possibly none, possibly all. If the
 *   file didn't exist, it may have been created.
 * - A `sync` that throws makes nothing durable. The bytes appended to the file since its last successful
 *   `sync` can still be read, but a later `sync` that succeeds doesn't make them durable, and any of them can
 *   come back with a different value after the next crash. Bytes appended after the failed `sync` aren't
 *   affected, and neither are truncations: the next `sync` that succeeds makes those durable.
 * - The other operations do nothing if they throw.
 */
export interface Disk {
  /** The names of all files, in no particular order. */
  list(): string[];
  /** The whole content of a file. */
  read(name: string): Uint8Array;
  /** Adds bytes at the end of a file. Creates the file if it doesn't exist. */
  append(name: string, data: Uint8Array): void;
  /** Cuts a file down to its first `length` bytes. */
  truncate(name: string, length: number): void;
  /** Makes the content of a file durable, but not its name. */
  sync(name: string): void;
  /** Renames a file. If `to` exists, it is replaced. */
  rename(from: string, to: string): void;
  /** Removes a file. */
  remove(name: string): void;
  /** Makes the list of names durable, but not the content of any file. */
  syncNames(): void;
}
// `read`, `truncate`, `sync`, `rename` and `remove` throw if the file doesn't exist.
