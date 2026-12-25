// The files of the store.
//
// Each file is named kv-<generation> and holds records: first a snapshot, then one record per change made after it.
// The store's content is in the file with the highest generation whose snapshot is valid. Everything else on the disk
// is left over: from a crash, or from an operation that failed.
//
// Reading (opening) never changes the disk. What an earlier crash or failure left behind is dealt with by the next
// change, before it returns.

import type { Disk } from "./disk.ts";
import { decode, encode, type Rec } from "./record.ts";

export interface Log {
  /** The snapshot and the changes that were on the disk when the log was opened, oldest first. */
  records: Rec[];
  /** Makes one change durable. If it throws, the change isn't part of the log, but a crash may still reveal it. */
  append(rec: Rec): void;
  /** Replaces everything by one snapshot. If it throws, the log has the same content as before. */
  replace(snapshot: Rec): void;
}

const NAME = /^kv-(\d+)$/;

export function openLog(disk: Disk): Log {
  let active: string | undefined;
  /** The size of the part of the active file that counts. */
  let length = 0;
  /** The active file may have bytes after `length`: a torn record, or one of a change that failed. */
  let hasTail = false;
  /** The list of names has changed since the last successful syncNames. */
  let namesDirty = false;
  /**
   * Files that may hold a valid snapshot, with a higher generation than the active file, though writing them failed.
   * They have to be durably gone before a change returns, or they could hide it after a crash.
   */
  let rivals: string[] = [];
  let lastGeneration = 0;
  let records: Rec[] = [];

  const files: { name: string; generation: number }[] = [];
  for (const name of disk.list()) {
    const match = NAME.exec(name);
    if (match) files.push({ name, generation: Number(match[1]) });
  }
  files.sort((a, b) => b.generation - a.generation);
  lastGeneration = files[0]?.generation ?? 0;
  for (const { name } of files) {
    const bytes = disk.read(name);
    const found: Rec[] = [];
    let end = 0;
    for (let next = decode(bytes, 0); next; next = decode(bytes, end)) {
      found.push(next.rec);
      end = next.end;
    }
    if (found.length === 0) continue;
    active = name;
    length = end;
    hasTail = bytes.length > end;
    records = found;
    break;
  }

  /** Starts a new file and makes it the active one. Its name isn't durable yet. */
  function startFile(snapshot: Rec): void {
    lastGeneration += 1;
    const name = `kv-${lastGeneration}`;
    const bytes = encode(snapshot);
    rivals.push(name);
    namesDirty = true;
    disk.append(name, bytes);
    disk.sync(name);
    // From here on it wins from every other file, whether the names become durable or not.
    active = name;
    length = bytes.length;
    hasTail = false;
    rivals = [];
  }

  function syncNames(): void {
    if (!namesDirty) return;
    disk.syncNames();
    namesDirty = false;
  }

  function removeRivals(): void {
    if (rivals.length === 0) return;
    const existing = new Set(disk.list()); // an append that failed may not have created the file
    while (rivals.length > 0) {
      const name = rivals[rivals.length - 1]!;
      if (existing.has(name)) disk.remove(name);
      rivals.pop();
    }
  }

  return {
    records,

    append(rec) {
      removeRivals();
      if (active === undefined) startFile({ time: -Infinity, ops: [] });
      const name = active!;
      if (hasTail) disk.truncate(name, length);
      const bytes = encode(rec);
      // Until everything below has worked, the record is a tail that the next change cuts off.
      hasTail = true;
      disk.append(name, bytes);
      disk.sync(name);
      syncNames();
      length += bytes.length;
      hasTail = false;
    },

    replace(snapshot) {
      startFile(snapshot);
      for (const name of disk.list()) if (name !== active) disk.remove(name);
      syncNames();
    },
  };
}
