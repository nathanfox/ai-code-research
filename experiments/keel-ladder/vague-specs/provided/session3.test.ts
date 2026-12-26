import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "../../src/store.ts";
import { MemoryDisk } from "./memory-disk.ts";

test("transact makes the changes and returns what the function returns", () => {
  const store = open(new MemoryDisk());
  const result = store.transact(() => {
    store.set("a", "1");
    store.set("b", "2");
    return 42;
  });
  assert.equal(result, 42);
  assert.deepEqual(store.keys(), ["a", "b"]);
});

test("throwing undoes the changes", () => {
  const store = open(new MemoryDisk());
  const error = new Error("stop");
  assert.throws(() => store.transact(() => {
    store.set("a", "1");
    throw error;
  }), (e) => e === error);
  assert.deepEqual(store.keys(), []);
});

test("transactions can be nested", () => {
  const store = open(new MemoryDisk());
  store.transact(() => {
    store.set("a", "1");
    store.transact(() => store.set("b", "2"));
  });
  assert.deepEqual(store.keys(), ["a", "b"]);
});
