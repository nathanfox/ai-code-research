///|
/// Raised for malformed CSV. See SPEC.md.
pub(all) suberror CsvError {
  CsvError(String)
}

///|
/// Parses CSV text into records of fields. See SPEC.md.
pub fn parse_csv(text : String) -> Array[Array[String]] raise CsvError {
  ignore(text)
  abort("not implemented")
}
