import assert from "node:assert/strict";
import { test } from "node:test";
import { run } from "../../src/sheet.ts";

function check(commands: string[], expected: string[]): void {
  assert.deepEqual(run(commands.join("\n") + "\n").split("\n"), [...expected, ""]);
}

test("undoes and redoes", () => {
  check(
    ["SET A1 1", "SET A1 2", "UNDO", "GET A1", "REDO", "GET A1"],
    ["OK", "OK", "OK", "1", "OK", "2"],
  );
});

test("undoes several changes", () => {
  check(
    ["SET A1 1", "SET A2 2", "SET A3 3", "UNDO 2", "SHOW"],
    ["OK", "OK", "OK", "OK", "A1 = 1"],
  );
});

test("undoing a deletion restores references", () => {
  check(
    ["SET A1 5", "SET B2 =A1", "DELETE ROW 1", "UNDO", "FORMULA B2"],
    ["OK", "OK", "OK", "OK", "=A1"],
  );
});

test("has nothing to undo or redo at first", () => {
  check(
    ["UNDO", "REDO"],
    ["ERR undo", "ERR redo"],
  );
});

test("a transaction is undone as a whole", () => {
  check(
    ["BEGIN", "SET A1 1", "SET A2 2", "COMMIT", "UNDO", "SHOW"],
    ["OK", "OK", "OK", "OK", "OK", "(no cells)"],
  );
});

test("rolls back a transaction", () => {
  check(
    ["SET A1 1", "BEGIN", "SET A1 2", "ROLLBACK", "GET A1"],
    ["OK", "OK", "OK", "OK", "1"],
  );
});

test("rejects a commit without a transaction", () => {
  check(
    ["COMMIT"],
    ["ERR transaction"],
  );
});
