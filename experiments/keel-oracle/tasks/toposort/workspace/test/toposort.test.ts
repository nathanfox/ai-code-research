import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { topoSort, CycleError } from "../src/toposort.ts";

function cycleOf(f: () => unknown): string[] {
  try {
    f();
  } catch (e) {
    assert.ok(e instanceof CycleError, `expected a CycleError, got ${e}`);
    return e.remaining;
  }
  assert.fail("expected a CycleError");
}

describe("topoSort", () => {
  test("orders nothing", () => {
    assert.deepEqual(topoSort({}), []);
  });

  test("orders a single task", () => {
    assert.deepEqual(topoSort({ a: [] }), ["a"]);
  });

  test("orders a chain, including tasks that aren't keys", () => {
    assert.deepEqual(topoSort({ c: ["b"], b: ["a"] }), ["a", "b", "c"]);
  });

  test("breaks ties by name", () => {
    assert.deepEqual(topoSort({ c: [], b: [], a: ["c"] }), ["b", "c", "a"]);
  });

  test("orders a diamond", () => {
    assert.deepEqual(topoSort({ d: ["b", "c"], b: ["a"], c: ["a"] }), ["a", "b", "c", "d"]);
  });

  test("ignores duplicate dependencies", () => {
    assert.deepEqual(topoSort({ b: ["a", "a"] }), ["a", "b"]);
  });

  test("orders the release pipeline", () => {
    const pipeline = {
      deploy: ["package", "migrate", "test"],
      package: ["build", "docs"],
      test: ["build", "config"],
      migrate: ["schema", "config"],
      build: ["compile", "assets"],
      docs: ["compile"],
      compile: ["codegen", "deps"],
      codegen: ["schema", "docs"],
      schema: ["deps"],
      assets: ["deps"],
      config: ["deps"],
      deps: [],
    };
    assert.deepEqual(topoSort(pipeline), [
      "deps", "assets", "config", "schema", "codegen", "compile",
      "build", "docs", "migrate", "package", "test", "deploy",
    ]);
  });
});

describe("cycles", () => {
  test("rejects a two-task cycle", () => {
    assert.deepEqual(cycleOf(() => topoSort({ a: ["b"], b: ["a"] })), ["a", "b"]);
  });

  test("rejects a task that depends on itself", () => {
    assert.deepEqual(cycleOf(() => topoSort({ a: ["a"] })), ["a"]);
  });

  test("reports tasks downstream of a cycle", () => {
    assert.deepEqual(cycleOf(() => topoSort({ a: ["b"], b: ["a"], c: ["a"], d: [] })), ["a", "b", "c"]);
  });
});
