// One log file. Each record is a length, a CRC-32 and a JSON payload, and holds one change (a whole
// transaction is one change). Compaction writes a snapshot to a second file and renames it over the log.
import type { Disk } from "./disk.ts";

export interface Store {
  get(key: string): string | undefined;
  set(key: string, value: string, ttl?: number): void;
  delete(key: string): boolean;
  touch(key: string, ttl?: number): boolean;
  expiresAt(key: string): number | undefined;
  keys(): string[];
  compact(): void;
  transact<T>(fn: () => T): T;
}

interface Entry { value: string; expires: number | null }
/** Set, delete, touch. JSON.stringify escapes unpaired surrogates, so any string survives UTF-8. */
type Op = ["s", string, string, number | null] | ["d", string] | ["t", string, number | null];
interface Change { time: number; ops: Op[] }

const LOG = "log";
const NEXT = "log.next";

const TABLE = Uint32Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n;
});
function crc32(data: Uint8Array): number {
  let c = 0xffffffff;
  for (const b of data) c = TABLE[(c ^ b) & 255]! ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function encode(change: Change): Uint8Array {
  const body = new TextEncoder().encode(JSON.stringify([change.time, ...change.ops]));
  const out = new Uint8Array(8 + body.length);
  const view = new DataView(out.buffer);
  view.setUint32(0, body.length);
  view.setUint32(4, crc32(body));
  out.set(body, 8);
  return out;
}

/** Reads the changes in a log, up to the first incomplete or damaged one. */
function decode(data: Uint8Array): { changes: Change[]; length: number } {
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const changes: Change[] = [];
  let at = 0;
  while (at + 8 <= data.length) {
    const end = at + 8 + view.getUint32(at);
    if (end > data.length) break;
    const body = data.subarray(at + 8, end);
    if (body.length === 0 || crc32(body) !== view.getUint32(at + 4)) break;
    const [time, ...ops] = JSON.parse(new TextDecoder().decode(body)) as [number, ...Op[]];
    changes.push({ time, ops });
    at = end;
  }
  return { changes, length: at };
}

function apply(entries: Map<string, Entry>, op: Op): void {
  if (op[0] === "s") entries.set(op[1], { value: op[2], expires: op[3] });
  else if (op[0] === "d") entries.delete(op[1]);
  else entries.set(op[1], { value: entries.get(op[1])!.value, expires: op[2] });
}

class LogStore implements Store {
  private entries = new Map<string, Entry>();
  private now: number;
  /** Bytes of the log that are durable. Anything after them is left from a failed change. */
  private length = 0;
  private clean = true;
  private namesDurable = true;
  /** The changes of the open transaction, or undefined outside one. */
  private pending: Op[] | undefined;
  private readonly disk: Disk;
  private readonly clock: () => number;

  constructor(disk: Disk, clock: () => number) {
    this.disk = disk;
    this.clock = clock;
    this.now = clock();
    if (!disk.list().includes(LOG)) return;
    const data = disk.read(LOG);
    const { changes, length } = decode(data);
    for (const { time, ops } of changes) {
      this.now = Math.max(this.now, time);
      for (const op of ops) apply(this.entries, op);
    }
    this.length = length;
    this.clean = length === data.length;
  }

  /** Starts a call: the time moves on, except inside a transaction. */
  private tick(): void {
    if (!this.pending) this.now = Math.max(this.now, this.clock());
  }

  private live(key: string): Entry | undefined {
    const e = this.entries.get(key);
    return e && (e.expires === null || e.expires > this.now) ? e : undefined;
  }

  private liveKeys(): string[] {
    return [...this.entries.keys()].filter((k) => this.live(k)).sort();
  }

  private write(ops: Op[]): void {
    const exists = this.disk.list().includes(LOG);
    if (!this.clean && exists) this.disk.truncate(LOG, this.length);
    const data = encode({ time: this.now, ops });
    this.clean = false;
    if (!exists) this.namesDurable = false;
    this.disk.append(LOG, data);
    this.disk.sync(LOG);
    if (!this.namesDurable) this.disk.syncNames();
    this.namesDurable = true;
    this.clean = true;
    this.length += data.length;
  }

  private change(op: Op): void {
    if (this.pending) this.pending.push(op);
    else this.write([op]);
    apply(this.entries, op);
  }

  get(key: string): string | undefined {
    this.tick();
    return this.live(key)?.value;
  }

  expiresAt(key: string): number | undefined {
    this.tick();
    return this.live(key)?.expires ?? undefined;
  }

  keys(): string[] {
    this.tick();
    return this.liveKeys();
  }

  set(key: string, value: string, ttl?: number): void {
    this.tick();
    this.change(["s", key, value, ttl === undefined ? null : this.now + ttl]);
  }

  delete(key: string): boolean {
    this.tick();
    if (!this.live(key)) return false;
    this.change(["d", key]);
    return true;
  }

  touch(key: string, ttl?: number): boolean {
    this.tick();
    if (!this.live(key)) return false;
    this.change(["t", key, ttl === undefined ? null : this.now + ttl]);
    return true;
  }

  transact<T>(fn: () => T): T {
    this.tick();
    const outer = this.pending;
    const before = new Map(this.entries);
    this.pending = [];
    try {
      const result = fn();
      if (outer) outer.push(...this.pending);
      else if (this.pending.length > 0) this.write(this.pending);
      return result;
    } catch (error) {
      this.entries = before;
      throw error;
    } finally {
      this.pending = outer;
    }
  }

  compact(): void {
    if (this.pending) throw new Error("compact inside a transaction");
    this.tick();
    const entries = new Map(this.liveKeys().map((k) => [k, this.entries.get(k)!]));
    const data = encode({ time: this.now, ops: [...entries].map(([k, e]): Op => ["s", k, e.value, e.expires]) });
    if (this.disk.list().includes(NEXT)) this.disk.remove(NEXT);
    this.disk.append(NEXT, data);
    this.disk.sync(NEXT);
    this.disk.rename(NEXT, LOG);
    // From here on the log is the new file, even if its name isn't durable yet.
    this.length = data.length;
    this.clean = true;
    this.namesDurable = false;
    this.disk.syncNames();
    this.namesDurable = true;
    this.entries = entries;
  }
}

export function open(disk: Disk, clock: () => number = Date.now): Store {
  return new LogStore(disk, clock);
}
