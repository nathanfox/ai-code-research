///|
/// Raised when the dependencies contain a cycle. The payload is `remaining`:
/// every task that couldn't be placed, sorted. See SPEC.md.
pub(all) suberror CycleError {
  CycleError(Array[String])
}

///|
/// Orders tasks so each comes after its dependencies. See SPEC.md.
pub fn topo_sort(
  deps : Map[String, Array[String]],
) -> Array[String] raise CycleError {
  ignore(deps)
  abort("not implemented")
}
