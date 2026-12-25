import type { Disk } from "../../src/disk.ts";

interface File { bytes: number[]; durable: number[] }

/** A disk in memory. crash() is the simplest crash there is: everything that isn't durable is gone. */
export class MemoryDisk implements Disk {
  private names = new Map<string, File>();
  private durableNames = new Map<string, File>();

  private file(name: string): File {
    const file = this.names.get(name);
    if (!file) throw new Error(`no such file: ${name}`);
    return file;
  }
  list(): string[] {
    return [...this.names.keys()];
  }
  read(name: string): Uint8Array {
    return Uint8Array.from(this.file(name).bytes);
  }
  append(name: string, data: Uint8Array): void {
    if (!this.names.has(name)) this.names.set(name, { bytes: [], durable: [] });
    const { bytes } = this.file(name);
    for (const b of data) bytes.push(b);
  }
  truncate(name: string, length: number): void {
    this.file(name).bytes.length = length;
  }
  sync(name: string): void {
    const file = this.file(name);
    file.durable = [...file.bytes];
  }
  rename(from: string, to: string): void {
    const file = this.file(from);
    this.names.delete(from);
    this.names.set(to, file);
  }
  remove(name: string): void {
    this.file(name);
    this.names.delete(name);
  }
  syncNames(): void {
    this.durableNames = new Map(this.names);
  }

  /** The total size of all files. */
  size(): number {
    return [...this.names.values()].reduce((n, file) => n + file.bytes.length, 0);
  }
  /** What is left after a crash. */
  crash(): MemoryDisk {
    const after = new MemoryDisk();
    for (const [name, { durable }] of this.durableNames) after.names.set(name, { bytes: [...durable], durable: [...durable] });
    after.durableNames = new Map(after.names);
    return after;
  }
}
