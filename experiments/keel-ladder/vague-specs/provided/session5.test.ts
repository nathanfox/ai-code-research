import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "../../src/store.ts";
import { MemoryDisk } from "./memory-disk.ts";

/** A disk that can be full. */
class FullDisk extends MemoryDisk {
  full = false;

  override append(name: string, data: Uint8Array): void {
    if (this.full) throw new Error("disk full");
    super.append(name, data);
  }
}

test("a full disk doesn't lose what was saved", () => {
  const disk = new FullDisk();
  const store = open(disk);
  store.set("a", "1");
  disk.full = true;
  try {
    store.set("b", "2");
  } catch {
    // Expected: there is no space for it.
  }
  assert.equal(open(disk.crash()).get("a"), "1");
});
