///|
fn alloc(total : Int64, weights : Array[Int64]) -> Array[Int64] raise {
  @allocate.allocate(total, weights)
}

///|
fn rejects(total : Int64, weights : Array[Int64]) -> Bool {
  (try Ok(@allocate.allocate(total, weights)) catch { e => Err(e) }) is Err(_)
}

///|
test "splits evenly when it can" {
  assert_eq(alloc(1000, [1, 1, 1, 1]), [250, 250, 250, 250])
}

///|
test "gives the leftover cent to the first part on a tie" {
  assert_eq(alloc(100, [1, 1, 1]), [34, 33, 33])
  assert_eq(alloc(5, [1, 1]), [3, 2])
}

///|
test "gives leftover cents to the largest remainders" {
  assert_eq(alloc(10, [1, 2]), [3, 7])
}

///|
test "allocates a single cent" {
  assert_eq(alloc(1, [1, 1, 1]), [1, 0, 0])
}

///|
test "allocates zero" {
  assert_eq(alloc(0, [1, 2]), [0, 0])
}

///|
test "gives nothing to a zero weight" {
  assert_eq(alloc(7, [0, 1]), [0, 7])
}

///|
test "rejects a negative or too large total" {
  assert_true(rejects(-1, [1]))
  assert_true(rejects(9_007_199_254_740_992, [1]))
}

///|
test "rejects bad weights" {
  assert_true(rejects(10, []))
  assert_true(rejects(10, [0, 0]))
  assert_true(rejects(10, [-1, 2]))
  assert_true(rejects(10, [9_007_199_254_740_992]))
}
