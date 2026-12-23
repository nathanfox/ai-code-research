import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { parseCsv, CsvError } from "../src/csv.ts";

describe("records", () => {
  test("parses one record", () => {
    assert.deepEqual(parseCsv("a,b,c"), [["a", "b", "c"]]);
  });

  test("parses several records", () => {
    assert.deepEqual(parseCsv("a,b\nc,d"), [["a", "b"], ["c", "d"]]);
  });

  test("a trailing line terminator does not add a record", () => {
    assert.deepEqual(parseCsv("a,b\n"), [["a", "b"]]);
  });

  test("keeps an empty line as a record", () => {
    assert.deepEqual(parseCsv("a\n\nb"), [["a"], [""], ["b"]]);
  });

  test("parses empty input as no records", () => {
    assert.deepEqual(parseCsv(""), []);
  });
});

describe("fields", () => {
  test("keeps empty fields", () => {
    assert.deepEqual(parseCsv("a,,b"), [["a", "", "b"]]);
    assert.deepEqual(parseCsv("a,"), [["a", ""]]);
  });

  test("does not trim spaces", () => {
    assert.deepEqual(parseCsv(" a , b "), [[" a ", " b "]]);
  });

  test("parses a quoted field containing a comma", () => {
    assert.deepEqual(parseCsv('"x,y",z'), [["x,y", "z"]]);
  });

  test("unescapes doubled quotes", () => {
    assert.deepEqual(parseCsv('"say ""hi"""'), [['say "hi"']]);
  });

  test("keeps a newline inside quotes", () => {
    assert.deepEqual(parseCsv('"a\nb",c'), [["a\nb", "c"]]);
  });
});

describe("line endings", () => {
  test("accepts CRLF", () => {
    assert.deepEqual(parseCsv("a,b\r\nc,d\r\n"), [["a", "b"], ["c", "d"]]);
  });

  test("treats a lone CR as data", () => {
    assert.deepEqual(parseCsv("a\rb"), [["a\rb"]]);
  });

  test("keeps the empty record after a final newline", () => {
    assert.deepEqual(parseCsv("a,b\n"), [["a", "b"], [""]]);
  });
});

describe("errors", () => {
  test("rejects a quote inside an unquoted field", () => {
    assert.throws(() => parseCsv('a"b'), CsvError);
  });

  test("rejects text after a closing quote", () => {
    assert.throws(() => parseCsv('"a"b'), CsvError);
  });

  test("rejects an unterminated quote", () => {
    assert.throws(() => parseCsv('"abc'), CsvError);
  });
});
