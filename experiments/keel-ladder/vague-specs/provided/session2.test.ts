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
  const before = disk.size();
  store.compact();
  assert.ok(disk.size() < before / 10, `${before} bytes before, ${disk.size()} after`);
});
