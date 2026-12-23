///|
fn sat(version : String, range : String) -> Bool raise {
  @semver.satisfies(version, range)
}

///|
fn rejects(version : String, range : String) -> Bool {
  (try Ok(@semver.satisfies(version, range)) catch { e => Err(e) }) is Err(_)
}

///|
test "matches an exact version" {
  assert_eq(sat("1.2.3", "1.2.3"), true)
  assert_eq(sat("1.2.4", "=1.2.3"), false)
}

///|
test "compares with > and <=" {
  assert_eq(sat("1.2.4", ">1.2.3"), true)
  assert_eq(sat("1.2.3", ">1.2.3"), false)
  assert_eq(sat("1.2.3", "<=1.2.3"), true)
}

///|
test "requires every comparator in a set" {
  assert_eq(sat("1.5.0", ">=1.2.3 <2.0.0"), true)
  assert_eq(sat("2.0.0", ">=1.2.3 <2.0.0"), false)
}

///|
test "accepts any set joined by ||" {
  assert_eq(sat("3.1.0", "^1.0.0 || ^3.0.0"), true)
  assert_eq(sat("2.1.0", "^1.0.0 || ^3.0.0"), false)
}

///|
test "caret allows minor and patch updates" {
  assert_eq(sat("1.9.9", "^1.2.3"), true)
  assert_eq(sat("2.0.0", "^1.2.3"), false)
}

///|
test "caret on 0.x allows patch updates only" {
  assert_eq(sat("0.2.9", "^0.2.3"), true)
  assert_eq(sat("0.3.0", "^0.2.3"), false)
}

///|
test "caret on 0.0.x allows nothing else" {
  assert_eq(sat("0.0.3", "^0.0.3"), true)
  assert_eq(sat("0.0.4", "^0.0.3"), false)
}

///|
test "tilde allows patch updates" {
  assert_eq(sat("1.2.9", "~1.2.3"), true)
  assert_eq(sat("1.3.0", "~1.2.3"), false)
}

///|
test "orders prerelease identifiers" {
  assert_eq(sat("1.0.0-alpha.1", ">1.0.0-alpha"), true)
  assert_eq(sat("1.0.0-beta.11", ">1.0.0-beta.2"), true)
  assert_eq(sat("1.0.0-rc.1", ">=1.0.0-beta <1.0.0"), true)
}

///|
test "excludes prereleases the range didn't ask for" {
  assert_eq(sat("1.2.4-beta", ">=1.2.3"), false)
  assert_eq(sat("2.0.0-alpha", "<2.0.0"), false)
}

///|
test "includes prereleases of the version a caret names" {
  assert_eq(sat("1.2.3-beta.3", "^1.2.3-beta.2"), true)
}

///|
test "rejects malformed versions" {
  assert_true(rejects("1.2", "^1.0.0"))
  assert_true(rejects("01.2.3", "^1.0.0"))
}

///|
test "rejects malformed ranges" {
  assert_true(rejects("1.2.3", ">= 1.2.3"))
  assert_true(rejects("1.2.3", "^1.2.3 ||"))
}
