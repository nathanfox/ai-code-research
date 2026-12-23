///|
fn rejects(text : String) -> Bool {
  (try Ok(@duration.parse_duration(text)) catch { e => Err(e) }) is Err(_)
}

///|
test "parses milliseconds" {
  assert_eq(@duration.parse_duration("250ms"), 250L)
}

///|
test "parses seconds" {
  assert_eq(@duration.parse_duration("2s"), 2_000L)
}

///|
test "parses minutes" {
  assert_eq(@duration.parse_duration("1m"), 60_000L)
}

///|
test "parses days" {
  assert_eq(@duration.parse_duration("1d"), 86_400_000L)
}

///|
test "parses hours and minutes" {
  assert_eq(@duration.parse_duration("1h30m"), 5_400_000L)
}

///|
test "parses every unit together" {
  assert_eq(@duration.parse_duration("1d1h1m1s1ms"), 90_061_001L)
}

///|
test "parses decimals" {
  assert_eq(@duration.parse_duration("1.5h"), 5_400_000L)
  assert_eq(@duration.parse_duration("0.5s"), 500L)
}

///|
test "rounds fractional milliseconds half up" {
  assert_eq(@duration.parse_duration("1.5ms"), 2L)
  assert_eq(@duration.parse_duration("0.4ms"), 0L)
}

///|
test "rejects the empty string" {
  assert_true(rejects(""))
}

///|
test "rejects a bare number" {
  assert_true(rejects("90"))
}

///|
test "rejects unknown units" {
  assert_true(rejects("5x"))
}

///|
test "rejects uppercase units" {
  assert_true(rejects("1H"))
}

///|
test "rejects whitespace" {
  assert_true(rejects("1h 30m"))
}

///|
test "rejects components out of order" {
  assert_true(rejects("30m1h"))
}

///|
test "rejects repeated units" {
  assert_true(rejects("1m1m"))
}

///|
test "rejects signs" {
  assert_true(rejects("-1s"))
}
