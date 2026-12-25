import type { Disk } from "./disk.ts";
import { openLog } from "./log.ts";
import type { Op } from "./record.ts";

export interface Store {
  /** The value of the key, or undefined if the key isn't in the store. */
  get(key: string): string | undefined;
  /** Adds the key or replaces its value. With `ttl`, the entry expires that many milliseconds from now. */
  set(key: string, value: string, ttl?: number): void;
  /** Removes the key. Returns whether it was in the store. */
  delete(key: string): boolean;
  /** All keys, in the order of the default sort(). */
  keys(): string[];
  /** Frees the space taken by old data. Throws inside a transaction. */
  compact(): void;
  /** Makes all changes that `fn` makes on the store durable together, or none of them if it throws. */
  transact<T>(fn: () => T): T;
  /** Replaces the expiry of the key and keeps its value. Returns whether the key was in the store. */
  touch(key: string, ttl?: number): boolean;
  /** The time at which the key expires, or undefined if it doesn't expire or isn't in the store. */
  expiresAt(key: string): number | undefined;
}

/** Never modified, so that a transaction can put an old one back. */
interface Entry {
  readonly value: string;
  readonly expires: number | undefined;
}

interface Transaction {
  ops: Op[];
  /** For each op: what the key had before it. */
  undo: { key: string; entry: Entry | undefined }[];
}

export function open(disk: Disk, clock: () => number = Date.now): Store {
  /** The time of the current call: the largest value of the clock and of the changes in the store. */
  let now = clock();

  /** May contain expired entries. */
  const entries = new Map<string, Entry>();
  /** The keys of `entries` in order, if known. */
  let sorted: string[] | undefined;
  /** The outermost transaction. Nested ones add to it. */
  let transaction: Transaction | undefined;

  const log = openLog(disk);
  for (const rec of log.records) {
    now = Math.max(now, rec.time);
    for (const op of rec.ops) apply(op);
  }
  log.records.length = 0;

  function put(key: string, entry: Entry | undefined): void {
    if (entry === undefined) {
      if (entries.delete(key)) sorted = undefined;
    } else {
      if (!entries.has(key)) sorted = undefined;
      entries.set(key, entry);
    }
  }

  function apply(op: Op): void {
    if (op.kind === "delete") return put(op.key, undefined);
    const value = op.kind === "set" ? op.value : entries.get(op.key)?.value;
    if (value !== undefined) put(op.key, { value, expires: op.expires });
  }

  /** Every method calls this first. */
  function tick(): void {
    if (transaction === undefined) now = Math.max(now, clock());
  }

  function live(key: string): Entry | undefined {
    const entry = entries.get(key);
    return entry && (entry.expires === undefined || entry.expires > now) ? entry : undefined;
  }

  function change(op: Op): void {
    if (transaction === undefined) {
      log.append({ time: now, ops: [op] });
    } else {
      transaction.ops.push(op);
      transaction.undo.push({ key: op.key, entry: entries.get(op.key) });
    }
    apply(op);
  }

  function rollBack(tx: Transaction, size: number): void {
    while (tx.undo.length > size) {
      const { key, entry } = tx.undo.pop()!;
      put(key, entry);
    }
    tx.ops.length = size;
  }

  const expiry = (ttl: number | undefined): number | undefined => (ttl === undefined ? undefined : now + ttl);

  return {
    get(key) {
      tick();
      return live(key)?.value;
    },

    set(key, value, ttl) {
      tick();
      change({ kind: "set", key, value, expires: expiry(ttl) });
    },

    delete(key) {
      tick();
      if (!live(key)) return false;
      change({ kind: "delete", key });
      return true;
    },

    touch(key, ttl) {
      tick();
      if (!live(key)) return false;
      change({ kind: "touch", key, expires: expiry(ttl) });
      return true;
    },

    expiresAt(key) {
      tick();
      return live(key)?.expires;
    },

    keys() {
      tick();
      sorted ??= [...entries.keys()].sort();
      return sorted.filter((key) => live(key) !== undefined);
    },

    compact() {
      tick();
      if (transaction !== undefined) throw new Error("compact can't be called inside a transaction");
      // Time doesn't run back while the store is open, so what has expired can go even if the rest fails.
      for (const key of [...entries.keys()]) if (!live(key)) put(key, undefined);
      const ops: Op[] = [];
      for (const [key, entry] of entries) ops.push({ kind: "set", key, value: entry.value, expires: entry.expires });
      log.replace({ time: now, ops });
    },

    transact(fn) {
      tick();
      const outer = transaction;
      const tx: Transaction = outer ?? { ops: [], undo: [] };
      const start = tx.ops.length;
      transaction = tx;
      try {
        const result = fn();
        if (outer === undefined && tx.ops.length > 0) log.append({ time: now, ops: tx.ops });
        return result;
      } catch (error) {
        rollBack(tx, start);
        throw error;
      } finally {
        transaction = outer;
      }
    },
  };
}
