import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "../../src/store.ts";
import { MemoryDisk } from "./memory-disk.ts";

test("compact keeps the content", () => {
  const store = open(new MemoryDisk());
  store.set("a", "1");
  store.set("b", "2");
  store.delete("a");
  store.compact();
  assert.deepEqual(store.keys(), ["b"]);
  assert.equal(store.get("b"), "2");
});

test("compact frees space", () => {
  const disk = new MemoryDisk();
  const store = open(disk);
  for (let i = 0; i < 500; i++) store.set("a", `value ${i}`);
  store.compact();
  assert.ok(disk.size() <= 200 + 100 + 8 * 10, `${disk.size()} bytes`);
});

test("the content survives a crash after compacting", () => {
  const disk = new MemoryDisk();
  const store = open(disk);
  store.set("a", "1");
  store.set("a", "2");
  store.compact();
  assert.equal(open(disk.crash()).get("a"), "2");
});

test("changes after compacting survive a crash", () => {
  const disk = new MemoryDisk();
  const store = open(disk);
  store.set("a", "1");
  store.compact();
  store.set("b", "2");
  store.delete("a");
  assert.deepEqual(open(disk.crash()).keys(), ["b"]);
});

test("compact works again and again", () => {
  const disk = new MemoryDisk();
  const store = open(disk);
  for (let i = 0; i < 5; i++) {
    store.set(`k${i}`, "x");
    store.compact();
  }
  assert.equal(open(disk.crash()).keys().length, 5);
});

test("an empty store can be compacted", () => {
  const disk = new MemoryDisk();
  open(disk).compact();
  assert.deepEqual(open(disk.crash()).keys(), []);
});
