import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "../../src/store.ts";
import { MemoryDisk } from "./memory-disk.ts";

test("an entry expires", () => {
  let now = 1000;
  const store = open(new MemoryDisk(), () => now);
  store.set("a", "1", 100);
  store.set("b", "2");
  now = 1050;
  assert.equal(store.get("a"), "1");
  now = 1200;
  assert.equal(store.get("a"), undefined);
  assert.deepEqual(store.keys(), ["b"]);
});

test("expiresAt", () => {
  const store = open(new MemoryDisk(), () => 1000);
  store.set("a", "1", 100);
  store.set("b", "2");
  assert.equal(store.expiresAt("a"), 1100);
  assert.equal(store.expiresAt("b"), undefined);
  assert.equal(store.expiresAt("c"), undefined);
});

test("touch gives a key more time", () => {
  let now = 1000;
  const store = open(new MemoryDisk(), () => now);
  store.set("a", "1", 100);
  now = 1050;
  assert.equal(store.touch("a", 100), true);
  assert.equal(store.touch("b", 100), false);
  now = 1120;
  assert.equal(store.get("a"), "1");
  assert.equal(store.expiresAt("a"), 1150);
});

test("expiry survives a crash", () => {
  let now = 1000;
  const disk = new MemoryDisk();
  open(disk, () => now).set("a", "1", 100);
  const after = open(disk.crash(), () => now);
  assert.equal(after.expiresAt("a"), 1100);
  now = 1200;
  assert.equal(after.get("a"), undefined);
});

test("expiry survives compacting", () => {
  const disk = new MemoryDisk();
  const store = open(disk, () => 1000);
  store.set("a", "1", 100);
  store.compact();
  assert.equal(open(disk.crash(), () => 1000).expiresAt("a"), 1100);
});

test("time doesn't run back while the store is open", () => {
  let now = 1000;
  const store = open(new MemoryDisk(), () => now);
  store.set("a", "1", 100);
  now = 1200;
  assert.equal(store.get("a"), undefined);
  now = 1000;
  assert.equal(store.get("a"), undefined);
});
