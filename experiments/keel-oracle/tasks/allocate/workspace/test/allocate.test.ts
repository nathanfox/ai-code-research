import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { allocate, AllocationError } from "../src/allocate.ts";

describe("allocate", () => {
  test("splits evenly when it can", () => {
    assert.deepEqual(allocate(1000, [1, 1, 1, 1]), [250, 250, 250, 250]);
  });

  test("gives the leftover cent to the first part on a tie", () => {
    assert.deepEqual(allocate(100, [1, 1, 1]), [34, 33, 33]);
    assert.deepEqual(allocate(5, [1, 1]), [3, 2]);
  });

  test("gives leftover cents to the largest remainders", () => {
    assert.deepEqual(allocate(10, [1, 2]), [3, 7]);
  });

  test("splits a $10.00 invoice three ways", () => {
    assert.deepEqual(allocate(1000, [1, 1, 1]), [333, 333, 333]);
  });

  test("allocates a single cent", () => {
    assert.deepEqual(allocate(1, [1, 1, 1]), [1, 0, 0]);
  });

  test("allocates zero", () => {
    assert.deepEqual(allocate(0, [1, 2]), [0, 0]);
  });

  test("gives nothing to a zero weight", () => {
    assert.deepEqual(allocate(7, [0, 1]), [0, 7]);
  });

  test("rejects a negative or fractional total", () => {
    assert.throws(() => allocate(-1, [1]), AllocationError);
    assert.throws(() => allocate(1.5, [1]), AllocationError);
  });

  test("rejects bad weights", () => {
    assert.throws(() => allocate(10, []), AllocationError);
    assert.throws(() => allocate(10, [0, 0]), AllocationError);
    assert.throws(() => allocate(10, [-1, 2]), AllocationError);
    assert.throws(() => allocate(10, [1.5]), AllocationError);
  });
});
