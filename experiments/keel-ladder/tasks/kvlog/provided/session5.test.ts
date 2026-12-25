import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "../../src/store.ts";
import { MemoryDisk } from "./memory-disk.ts";

/** A disk whose next append, or next sync, fails. */
class FailingDisk extends MemoryDisk {
  error = new Error("disk full");
  failAppend = false;
  failSync = false;

  override append(name: string, data: Uint8Array): void {
    if (this.failAppend) {
      this.failAppend = false;
      throw this.error;
    }
    super.append(name, data);
  }
  override sync(name: string): void {
    if (this.failSync) {
      this.failSync = false;
      throw this.error;
    }
    super.sync(name);
  }
}

test("a failed append is reported, and changes nothing", () => {
  const disk = new FailingDisk();
  const store = open(disk);
  store.set("a", "1");
  disk.failAppend = true;
  assert.throws(() => store.set("a", "2"), (e) => e === disk.error);
  assert.equal(store.get("a"), "1");
});

test("a failed sync is reported, and changes nothing", () => {
  const disk = new FailingDisk();
  const store = open(disk);
  store.set("a", "1");
  disk.failSync = true;
  assert.throws(() => store.delete("a"), (e) => e === disk.error);
  assert.equal(store.get("a"), "1");
});

test("the store works again after a failure", () => {
  const disk = new FailingDisk();
  const store = open(disk);
  store.set("a", "1");
  disk.failSync = true;
  assert.throws(() => store.set("b", "2"));
  store.set("c", "3");
  assert.deepEqual(store.keys(), ["a", "c"]);
  assert.deepEqual(open(disk.crash()).keys(), ["a", "c"]);
});

test("a failed transaction is undone", () => {
  const disk = new FailingDisk();
  const store = open(disk);
  store.set("a", "1");
  disk.failAppend = true;
  assert.throws(() => store.transact(() => {
    store.set("b", "2");
    store.delete("a");
  }), (e) => e === disk.error);
  assert.deepEqual(store.keys(), ["a"]);
});

test("a failed compact keeps the content", () => {
  const disk = new FailingDisk();
  const store = open(disk);
  store.set("a", "1");
  disk.failSync = true;
  assert.throws(() => store.compact(), (e) => e === disk.error);
  store.set("b", "2");
  assert.deepEqual(open(disk.crash()).keys(), ["a", "b"]);
});
