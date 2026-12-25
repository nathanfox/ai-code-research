import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "../../src/store.ts";
import { MemoryDisk } from "./memory-disk.ts";

test("transact returns what the function returns", () => {
  const store = open(new MemoryDisk());
  assert.equal(store.transact(() => 42), 42);
});

test("reads see the transaction's own changes", () => {
  const store = open(new MemoryDisk());
  store.set("a", "1");
  store.transact(() => {
    store.set("b", "2");
    assert.equal(store.delete("a"), true);
    assert.deepEqual(store.keys(), ["b"]);
  });
  assert.deepEqual(store.keys(), ["b"]);
});

test("a transaction survives a crash", () => {
  const disk = new MemoryDisk();
  const store = open(disk);
  store.transact(() => {
    store.set("a", "1");
    store.set("b", "2");
  });
  assert.deepEqual(open(disk.crash()).keys(), ["a", "b"]);
});

test("a crash inside a transaction leaves nothing of it", () => {
  const disk = new MemoryDisk();
  const store = open(disk);
  store.set("a", "1");
  store.transact(() => {
    store.set("b", "2");
    assert.deepEqual(open(disk.crash()).keys(), ["a"]);
  });
});

test("throwing undoes the changes", () => {
  const store = open(new MemoryDisk());
  store.set("a", "1");
  const error = new Error("stop");
  assert.throws(() => store.transact(() => {
    store.set("a", "2");
    store.set("b", "2");
    throw error;
  }), (e) => e === error);
  assert.equal(store.get("a"), "1");
  assert.deepEqual(store.keys(), ["a"]);
});

test("an inner transaction can fail on its own", () => {
  const store = open(new MemoryDisk());
  store.transact(() => {
    store.set("a", "1");
    assert.throws(() => store.transact(() => {
      store.set("b", "2");
      throw new Error("stop");
    }));
    store.set("c", "3");
  });
  assert.deepEqual(store.keys(), ["a", "c"]);
});

test("compact isn't allowed in a transaction", () => {
  const store = open(new MemoryDisk());
  assert.throws(() => store.transact(() => store.compact()));
});
