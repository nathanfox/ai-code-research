import assert from "node:assert/strict";
import { test } from "node:test";
import { run } from "../../src/sheet.ts";

function check(commands: string[], expected: string[]): void {
  assert.deepEqual(run(commands.join("\n") + "\n").split("\n"), [...expected, ""]);
}

test("copies a formula with relative references", () => {
  check(
    ["SET A1 1", "SET A2 2", "SET B1 =A1*10", "COPY B1 B2", "FORMULA B2", "GET B2"],
    ["OK", "OK", "OK", "OK", "=A2*10", "20"],
  );
});

test("keeps absolute references when copying", () => {
  check(
    ["SET B1 =$A$1+A$1+$A1", "COPY B1 C2", "FORMULA C2"],
    ["OK", "OK", "=$A$1+B$1+$A2"],
  );
});

test("copies a block", () => {
  check(
    ["SET A1 1", "SET B1 2", "COPY A1:B1 A3", "SHOW"],
    ["OK", "OK", "OK", "A1 = 1", "B1 = 2", "A3 = 1", "B3 = 2"],
  );
});

test("a copied reference can leave the sheet", () => {
  check(
    ["SET B2 =A1", "COPY B2 A1", "FORMULA A1"],
    ["OK", "OK", "=#REF!"],
  );
});

test("moves a cell and the references to it", () => {
  check(
    ["SET A1 5", "SET B1 =A1+1", "MOVE A1 C3", "FORMULA B1", "SHOW"],
    ["OK", "OK", "OK", "=C3+1", "B1 = 6", "C3 = 5"],
  );
});

test("refuses an area that doesn't fit", () => {
  check(
    ["SET A1 1", "COPY A1:B2 Z1"],
    ["OK", "ERR full"],
  );
});
