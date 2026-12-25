import assert from "node:assert/strict";
import { test } from "node:test";
import { run } from "../../src/sheet.ts";

function check(commands: string[], expected: string[]): void {
  assert.deepEqual(run(commands.join("\n") + "\n").split("\n"), [...expected, ""]);
}

test("names a cell", () => {
  check(
    ["SET A1 5", "NAME rate A1", "SET B1 =rate*2", "GET B1", "FORMULA B1"],
    ["OK", "OK", "OK", "10", "=RATE*2"],
  );
});

test("names a range", () => {
  check(
    ["SET A1 1", "SET A2 2", "NAME data A1:A2", "SET B1 =SUM(data)", "GET B1"],
    ["OK", "OK", "OK", "OK", "3"],
  );
});

test("lists names", () => {
  check(
    ["NAMES", "NAME b A1", "NAME a B1:C2", "NAMES"],
    ["(no names)", "OK", "OK", "A = B1:C2", "B = A1"],
  );
});

test("reports an unknown name", () => {
  check(
    ["SET A1 =rate", "GET A1"],
    ["OK", "#NAME?"],
  );
});

test("a name follows its cell", () => {
  check(
    ["SET A1 5", "NAME x A1", "SET B1 =x", "INSERT ROW 1", "NAMES", "GET B2"],
    ["OK", "OK", "OK", "OK", "X = A2", "5"],
  );
});

test("undoes a definition", () => {
  check(
    ["NAME x A1", "UNDO", "NAMES"],
    ["OK", "OK", "(no names)"],
  );
});

test("rejects a name that looks like a cell", () => {
  check(
    ["NAME A1 B1"],
    ["ERR name"],
  );
});
