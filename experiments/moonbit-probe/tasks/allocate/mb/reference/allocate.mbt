///|
/// Raised for invalid input. See SPEC.md.
pub(all) suberror AllocationError {
  AllocationError(String)
}

///|
const MAX_SAFE : Int64 = 9_007_199_254_740_991L

///|
fn is_count(x : Int64) -> Bool {
  x >= 0L && x <= MAX_SAFE
}

///|
/// Splits `total` cents into parts proportional to `weights`. See SPEC.md.
pub fn allocate(
  total : Int64,
  weights : Array[Int64],
) -> Array[Int64] raise AllocationError {
  if !is_count(total) {
    raise AllocationError("total must be between 0 and 2^53 - 1, got \{total}")
  }
  if weights.length() == 0 || !weights.iter().all(is_count) {
    raise AllocationError(
      "weights must be a non-empty array of integers between 0 and 2^53 - 1",
    )
  }
  // BigInt keeps total × weight exact; it can exceed 2^63.
  let t = @bigint.BigInt::from_int64(total)
  let w = weights.map(@bigint.BigInt::from_int64)
  let mut sum = 0N
  for x in w {
    sum = sum + x
  }
  if sum == 0N {
    raise AllocationError("at least one weight must be above zero")
  }
  let parts = w.map(x => t * x / sum)
  let rems = w.map(x => t * x % sum) // over the same denominator, so comparable
  let mut left = t
  for p in parts {
    left = left - p
  }
  let order = Array::makei(w.length(), i => i)
  order.sort_by((a, b) => {
    if rems[a] == rems[b] {
      a - b
    } else if rems[a] > rems[b] {
      -1
    } else {
      1
    }
  })
  for i in order {
    if left == 0N {
      break
    }
    parts[i] = parts[i] + 1N
    left = left - 1N
  }
  parts.map(p => p.to_int64())
}
