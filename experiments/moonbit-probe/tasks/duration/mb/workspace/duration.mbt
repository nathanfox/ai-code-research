///|
/// Raised for any input that doesn't follow the format. See SPEC.md.
pub(all) suberror DurationError {
  DurationError(String)
}

///|
/// Converts a duration such as "1h30m" to milliseconds. See SPEC.md.
pub fn parse_duration(text : String) -> Int64 raise DurationError {
  ignore(text)
  abort("not implemented")
}
