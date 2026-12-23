///|
fn order(deps : Map[String, Array[String]]) -> Array[String] raise {
  @toposort.topo_sort(deps)
}

///|
fn cycle_of(deps : Map[String, Array[String]]) -> Array[String] raise {
  try @toposort.topo_sort(deps) catch {
    @toposort.CycleError(remaining) => remaining
  } noraise {
    _ => fail("expected a CycleError")
  }
}

///|
test "orders nothing" {
  assert_eq(order({}), [])
}

///|
test "orders a single task" {
  assert_eq(order({ "a": [] }), ["a"])
}

///|
test "orders a chain, including tasks that aren't keys" {
  assert_eq(order({ "c": ["b"], "b": ["a"] }), ["a", "b", "c"])
}

///|
test "breaks ties by name" {
  assert_eq(order({ "c": [], "b": [], "a": ["c"] }), ["b", "c", "a"])
}

///|
test "orders a diamond" {
  assert_eq(order({ "d": ["b", "c"], "b": ["a"], "c": ["a"] }), [
    "a", "b", "c", "d",
  ])
}

///|
test "ignores duplicate dependencies" {
  assert_eq(order({ "b": ["a", "a"] }), ["a", "b"])
}

///|
test "rejects a two-task cycle" {
  assert_eq(cycle_of({ "a": ["b"], "b": ["a"] }), ["a", "b"])
}

///|
test "rejects a task that depends on itself" {
  assert_eq(cycle_of({ "a": ["a"] }), ["a"])
}

///|
test "reports tasks downstream of a cycle" {
  assert_eq(cycle_of({ "a": ["b"], "b": ["a"], "c": ["a"], "d": [] }), [
    "a", "b", "c",
  ])
}
