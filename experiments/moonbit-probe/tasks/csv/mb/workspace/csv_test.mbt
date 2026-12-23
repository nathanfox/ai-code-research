///|
fn parse(text : String) -> Array[Array[String]] raise {
  @csv.parse_csv(text)
}

///|
fn rejects(text : String) -> Bool {
  (try Ok(@csv.parse_csv(text)) catch { e => Err(e) }) is Err(_)
}

///|
test "parses one record" {
  assert_eq(parse("a,b,c"), [["a", "b", "c"]])
}

///|
test "parses several records" {
  assert_eq(parse("a,b\nc,d"), [["a", "b"], ["c", "d"]])
}

///|
test "a trailing line terminator does not add a record" {
  assert_eq(parse("a,b\n"), [["a", "b"]])
}

///|
test "keeps an empty line as a record" {
  assert_eq(parse("a\n\nb"), [["a"], [""], ["b"]])
}

///|
test "parses empty input as no records" {
  assert_eq(parse(""), [])
}

///|
test "keeps empty fields" {
  assert_eq(parse("a,,b"), [["a", "", "b"]])
  assert_eq(parse("a,"), [["a", ""]])
}

///|
test "does not trim spaces" {
  assert_eq(parse(" a , b "), [[" a ", " b "]])
}

///|
test "parses a quoted field containing a comma" {
  assert_eq(parse("\"x,y\",z"), [["x,y", "z"]])
}

///|
test "unescapes doubled quotes" {
  assert_eq(parse("\"say \"\"hi\"\"\""), [["say \"hi\""]])
}

///|
test "keeps a newline inside quotes" {
  assert_eq(parse("\"a\nb\",c"), [["a\nb", "c"]])
}

///|
test "accepts CRLF" {
  assert_eq(parse("a,b\r\nc,d\r\n"), [["a", "b"], ["c", "d"]])
}

///|
test "treats a lone CR as data" {
  assert_eq(parse("a\rb"), [["a\rb"]])
}

///|
test "rejects a quote inside an unquoted field" {
  assert_true(rejects("a\"b"))
}

///|
test "rejects text after a closing quote" {
  assert_true(rejects("\"a\"b"))
}

///|
test "rejects an unterminated quote" {
  assert_true(rejects("\"abc"))
}
