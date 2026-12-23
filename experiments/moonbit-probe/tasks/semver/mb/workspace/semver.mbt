///|
/// Raised for an invalid version or range. See SPEC.md.
pub(all) suberror SemverError {
  SemverError(String)
}

///|
/// Reports whether `version` satisfies `range`. See SPEC.md.
pub fn satisfies(version : String, range : String) -> Bool raise SemverError {
  ignore(version)
  ignore(range)
  abort("not implemented")
}
