import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "../../src/store.ts";
import { MemoryDisk } from "./memory-disk.ts";

test("a new store is empty", () => {
  const store = open(new MemoryDisk());
  assert.deepEqual(store.keys(), []);
  assert.equal(store.get("a"), undefined);
});

test("set and get", () => {
  const store = open(new MemoryDisk());
  store.set("a", "1");
  store.set("b", "2");
  store.set("a", "3");
  assert.equal(store.get("a"), "3");
  assert.equal(store.get("b"), "2");
});

test("delete says whether the key was there", () => {
  const store = open(new MemoryDisk());
  store.set("a", "1");
  assert.equal(store.delete("a"), true);
  assert.equal(store.delete("a"), false);
  assert.equal(store.get("a"), undefined);
});

test("keys are sorted", () => {
  const store = open(new MemoryDisk());
  for (const key of ["pear", "apple", "fig"]) store.set(key, "x");
  assert.deepEqual(store.keys(), ["apple", "fig", "pear"]);
});

test("changes survive a crash", () => {
  const disk = new MemoryDisk();
  const store = open(disk);
  store.set("a", "1");
  store.set("b", "2");
  store.delete("a");
  const after = open(disk.crash());
  assert.deepEqual(after.keys(), ["b"]);
  assert.equal(after.get("b"), "2");
});
