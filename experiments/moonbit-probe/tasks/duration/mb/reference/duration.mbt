///|
/// Raised for any input that doesn't follow the format. See SPEC.md.
pub(all) suberror DurationError {
  DurationError(String)
}

///|
let units : Array[(String, Int64)] = [
  ("d", 86_400_000L),
  ("h", 3_600_000L),
  ("m", 60_000L),
  ("s", 1_000L),
  ("ms", 1L),
]

///|
fn is_digit(c : UInt16) -> Bool {
  c >= 48 && c <= 57
}

///|
/// Converts a duration such as "1h30m" to milliseconds. See SPEC.md.
pub fn parse_duration(text : String) -> Int64 raise DurationError {
  let n = text.length()
  if n == 0 {
    raise DurationError("empty duration")
  }
  // Exact sum as num / den, den a power of ten.
  let mut num = 0N
  let mut den = 1N
  let mut next = 0 // index into units of the smallest unit still allowed
  let mut i = 0
  while i < n {
    let mut digits = 0N
    let mut scale = 1N
    let start = i
    while i < n && is_digit(text[i]) {
      digits = digits * 10N + @bigint.BigInt::from_int(text[i].to_int() - 48)
      i += 1
    }
    if i == start {
      raise DurationError("expected a number in \{text}")
    }
    if i < n && text[i] == 46 {
      i += 1
      let fstart = i
      while i < n && is_digit(text[i]) {
        digits = digits * 10N + @bigint.BigInt::from_int(text[i].to_int() - 48)
        scale = scale * 10N
        i += 1
      }
      if i == fstart {
        raise DurationError("expected digits after '.' in \{text}")
      }
    }
    // Longest unit first: "ms" before "m".
    let unit = if i + 1 < n && text[i] == 109 && text[i + 1] == 115 {
      4
    } else if i < n && text[i] == 100 {
      0
    } else if i < n && text[i] == 104 {
      1
    } else if i < n && text[i] == 109 {
      2
    } else if i < n && text[i] == 115 {
      3
    } else {
      raise DurationError("expected a unit in \{text}")
    }
    if unit < next {
      raise DurationError("units out of order or repeated in \{text}")
    }
    i += units[unit].0.length()
    next = unit + 1
    let ms = @bigint.BigInt::from_int64(units[unit].1)
    num = num * scale + digits * ms * den
    den = den * scale
  }
  // Round half up: floor(num / den + 1/2).
  ((num * 2N + den) / (den * 2N)).to_int64()
}
