import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { parseDuration, DurationError } from "../src/duration.ts";

describe("parseDuration", () => {
  test("parses milliseconds", () => {
    assert.equal(parseDuration("250ms"), 250);
  });

  test("parses seconds", () => {
    assert.equal(parseDuration("2s"), 2_000);
  });

  test("parses minutes", () => {
    assert.equal(parseDuration("1m"), 60_000);
  });

  test("parses days", () => {
    assert.equal(parseDuration("1d"), 86_400_000);
  });

  test("parses hours and minutes", () => {
    assert.equal(parseDuration("1h30m"), 5_400_000);
  });

  test("parses every unit together", () => {
    assert.equal(parseDuration("1d1h1m1s1ms"), 90_061_001);
  });

  test("parses decimals", () => {
    assert.equal(parseDuration("1.5h"), 5_400_000);
    assert.equal(parseDuration("0.5s"), 500);
  });

  test("rounds fractional milliseconds half up", () => {
    assert.equal(parseDuration("1.5ms"), 2);
    assert.equal(parseDuration("0.4ms"), 0);
  });

  test("treats a trailing number after hours as minutes", () => {
    assert.equal(parseDuration("1h30"), 5_400_000);
  });

  test("rejects the empty string", () => {
    assert.throws(() => parseDuration(""), DurationError);
  });

  test("rejects a bare number", () => {
    assert.throws(() => parseDuration("90"), DurationError);
  });

  test("rejects unknown units", () => {
    assert.throws(() => parseDuration("5x"), DurationError);
  });

  test("rejects uppercase units", () => {
    assert.throws(() => parseDuration("1H"), DurationError);
  });

  test("rejects whitespace", () => {
    assert.throws(() => parseDuration("1h 30m"), DurationError);
  });

  test("rejects components out of order", () => {
    assert.throws(() => parseDuration("30m1h"), DurationError);
  });

  test("rejects repeated units", () => {
    assert.throws(() => parseDuration("1m1m"), DurationError);
  });

  test("rejects signs", () => {
    assert.throws(() => parseDuration("-1s"), DurationError);
  });
});
