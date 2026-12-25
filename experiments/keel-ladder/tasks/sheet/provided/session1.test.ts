import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { run } from "../../src/sheet.ts";

function check(commands: string[], expected: string[]): void {
  assert.deepEqual(run(commands.join("\n") + "\n").split("\n"), [...expected, ""]);
}

test("stores integers and texts", () => {
  check(
    ["SET A1 5", "SET B1 hello world", "GET A1", "GET B1", "GET C1"],
    ["OK", "OK", "5", "hello world", "(empty)"],
  );
});

test("evaluates formulas with precedence", () => {
  check(
    ["SET A1 =2+3*4", "SET A2 =(2+3)*4", "GET A1", "GET A2"],
    ["OK", "OK", "14", "20"],
  );
});

test("formulas follow the cells they refer to", () => {
  check(
    ["SET A1 5", "SET B1 =A1*2", "GET B1", "SET A1 7", "GET B1"],
    ["OK", "OK", "10", "OK", "14"],
  );
});

test("sums and counts a range", () => {
  check(
    ["SET A1 1", "SET A2 2", "SET A3 3", "SET B1 =SUM(A1:A3)", "SET B2 =COUNT(A1:A3)", "GET B1", "GET B2"],
    ["OK", "OK", "OK", "OK", "OK", "6", "3"],
  );
});

test("chooses with IF", () => {
  check(
    ["SET A1 10", "SET B1 =IF(A1>5,1,2)", "GET B1"],
    ["OK", "OK", "1"],
  );
});

test("shows the sheet and prints formulas", () => {
  check(
    ["SET B1 =a1 + 1", "SET A1 4", "FORMULA B1", "SHOW"],
    ["OK", "OK", "=A1+1", "A1 = 4", "B1 = 5"],
  );
});

test("reports errors", () => {
  check(
    ["SET A1 =1/0", "GET A1", "SET A2 =1+", "BOGUS"],
    ["OK", "#DIV/0!", "ERR formula", "ERR command"],
  );
});

test("detects a cycle", () => {
  check(
    ["SET A1 =B1", "SET B1 =A1", "GET A1"],
    ["OK", "OK", "#CYCLE!"],
  );
});

test("runs from the command line", () => {
  const result = spawnSync(process.execPath, ["src/main.ts"], { input: "SET A1 1\nSHOW\n", encoding: "utf8" });
  assert.equal(result.stdout, "OK\nA1 = 1\n");
});
