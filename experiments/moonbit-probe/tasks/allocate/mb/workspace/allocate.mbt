///|
/// Raised for invalid input. See SPEC.md.
pub(all) suberror AllocationError {
  AllocationError(String)
}

///|
/// Splits `total` cents into parts proportional to `weights`. See SPEC.md.
pub fn allocate(
  total : Int64,
  weights : Array[Int64],
) -> Array[Int64] raise AllocationError {
  ignore(total)
  ignore(weights)
  abort("not implemented")
}
