import assert from "node:assert/strict";
import { test } from "node:test";
import { run } from "../../src/sheet.ts";

function check(commands: string[], expected: string[]): void {
  assert.deepEqual(run(commands.join("\n") + "\n").split("\n"), [...expected, ""]);
}

test("inserts a row", () => {
  check(
    ["SET A1 1", "SET A2 2", "INSERT ROW 2", "SHOW"],
    ["OK", "OK", "OK", "A1 = 1", "A3 = 2"],
  );
});

test("deletes a column", () => {
  check(
    ["SET A1 1", "SET B1 2", "SET C1 3", "DELETE COL B", "SHOW"],
    ["OK", "OK", "OK", "OK", "A1 = 1", "B1 = 3"],
  );
});

test("formulas follow cells that move", () => {
  check(
    ["SET A2 5", "SET B2 =A2*2", "INSERT ROW 1", "FORMULA B3", "GET B3"],
    ["OK", "OK", "OK", "=A3*2", "10"],
  );
});

test("a reference to a deleted cell is lost", () => {
  check(
    ["SET A2 5", "SET B1 =A2", "DELETE ROW 2", "FORMULA B1", "GET B1"],
    ["OK", "OK", "OK", "=#REF!", "#REF!"],
  );
});

test("a range grows and shrinks", () => {
  check(
    ["SET B1 =SUM(A1:A3)", "INSERT ROW 2", "FORMULA B1", "DELETE ROW 2 2", "FORMULA B1"],
    ["OK", "OK", "=SUM(A1:A4)", "OK", "=SUM(A1:A2)"],
  );
});

test("refuses to push a cell off the sheet", () => {
  check(
    ["SET A99 1", "INSERT ROW 1", "GET A99"],
    ["OK", "ERR full", "1"],
  );
});
