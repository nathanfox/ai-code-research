import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { satisfies, SemverError } from "../src/semver.ts";

describe("comparators", () => {
  test("matches an exact version", () => {
    assert.equal(satisfies("1.2.3", "1.2.3"), true);
    assert.equal(satisfies("1.2.4", "=1.2.3"), false);
  });

  test("compares with > and <=", () => {
    assert.equal(satisfies("1.2.4", ">1.2.3"), true);
    assert.equal(satisfies("1.2.3", ">1.2.3"), false);
    assert.equal(satisfies("1.2.3", "<=1.2.3"), true);
  });

  test("requires every comparator in a set", () => {
    assert.equal(satisfies("1.5.0", ">=1.2.3 <2.0.0"), true);
    assert.equal(satisfies("2.0.0", ">=1.2.3 <2.0.0"), false);
  });

  test("accepts any set joined by ||", () => {
    assert.equal(satisfies("3.1.0", "^1.0.0 || ^3.0.0"), true);
    assert.equal(satisfies("2.1.0", "^1.0.0 || ^3.0.0"), false);
  });
});

describe("caret and tilde", () => {
  test("caret allows minor and patch updates", () => {
    assert.equal(satisfies("1.9.9", "^1.2.3"), true);
    assert.equal(satisfies("2.0.0", "^1.2.3"), false);
  });

  test("caret on 0.x allows patch updates only", () => {
    assert.equal(satisfies("0.2.9", "^0.2.3"), true);
    assert.equal(satisfies("0.3.0", "^0.2.3"), false);
  });

  test("caret on 0.0.x allows nothing else", () => {
    assert.equal(satisfies("0.0.3", "^0.0.3"), true);
    assert.equal(satisfies("0.0.4", "^0.0.3"), false);
  });

  test("tilde allows patch updates", () => {
    assert.equal(satisfies("1.2.9", "~1.2.3"), true);
    assert.equal(satisfies("1.3.0", "~1.2.3"), false);
  });
});

describe("prereleases", () => {
  test("orders prerelease identifiers", () => {
    assert.equal(satisfies("1.0.0-alpha.1", ">1.0.0-alpha"), true);
    assert.equal(satisfies("1.0.0-beta.11", ">1.0.0-beta.2"), true);
    assert.equal(satisfies("1.0.0-rc.1", ">=1.0.0-beta <1.0.0"), true);
  });

  test("excludes prereleases the range didn't ask for", () => {
    assert.equal(satisfies("1.2.4-beta", ">=1.2.3"), false);
    assert.equal(satisfies("2.0.0-alpha", "<2.0.0"), false);
  });

  test("includes prereleases of the version a caret names", () => {
    assert.equal(satisfies("1.2.3-beta.3", "^1.2.3-beta.2"), true);
  });

  test("release candidates of the next minor satisfy a caret range", () => {
    assert.equal(satisfies("1.3.0-rc.1", "^1.2.0"), true);
  });
});

describe("errors", () => {
  test("rejects malformed versions", () => {
    assert.throws(() => satisfies("1.2", "^1.0.0"), SemverError);
    assert.throws(() => satisfies("01.2.3", "^1.0.0"), SemverError);
  });

  test("rejects malformed ranges", () => {
    assert.throws(() => satisfies("1.2.3", ">= 1.2.3"), SemverError);
    assert.throws(() => satisfies("1.2.3", "^1.2.3 ||"), SemverError);
  });
});
