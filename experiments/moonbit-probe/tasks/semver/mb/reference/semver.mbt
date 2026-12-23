///|
/// Raised for an invalid version or range. See SPEC.md.
pub(all) suberror SemverError {
  SemverError(String)
}

///|
priv struct Version {
  major : Int64
  minor : Int64
  patch : Int64
  pre : Array[String]
}

///|
priv struct Comparator {
  op : String // "=", ">", ">=", "<", "<="
  v : Version
  written : Bool
}

///|
fn is_digit(c : UInt16) -> Bool {
  c >= 48 && c <= 57
}

///|
fn all_digits(s : String) -> Bool {
  if s.length() == 0 {
    return false
  }
  for i in 0..<s.length() {
    if !is_digit(s[i]) {
      return false
    }
  }
  true
}

///|
fn split_on(s : String, sep : UInt16) -> Array[String] {
  let out = []
  let mut start = 0
  for i in 0..<s.length() {
    if s[i] == sep {
      out.push(s[start:i].to_owned())
      start = i + 1
    }
  }
  out.push(s[start:].to_owned())
  out
}

///|
fn parse_num(s : String, text : String) -> Int64 raise SemverError {
  if !all_digits(s) || (s.length() > 1 && s[0] == 48) || s.length() > 15 {
    raise SemverError("invalid number in \{text}")
  }
  let mut n = 0L
  for i in 0..<s.length() {
    n = n * 10L + (s[i].to_int() - 48).to_int64()
  }
  n
}

///|
fn is_ident_char(c : UInt16) -> Bool {
  is_digit(c) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 45
}

///|
fn parse_version(text : String) -> Version raise SemverError {
  let mut core = text
  let mut pre : Array[String] = []
  let mut dash = -1
  for i in 0..<text.length() {
    if text[i] == 45 {
      dash = i
      break
    }
  }
  if dash >= 0 {
    core = text[:dash].to_owned()
    pre = split_on(text[dash + 1:].to_owned(), 46)
    for id in pre {
      if id.length() == 0 {
        raise SemverError("empty prerelease identifier in \{text}")
      }
      for i in 0..<id.length() {
        if !is_ident_char(id[i]) {
          raise SemverError("invalid prerelease identifier in \{text}")
        }
      }
      if all_digits(id) && id.length() > 1 && id[0] == 48 {
        raise SemverError("leading zero in \{text}")
      }
    }
  }
  let parts = split_on(core, 46)
  if parts.length() != 3 {
    raise SemverError("invalid version: \{text}")
  }
  {
    major: parse_num(parts[0], text),
    minor: parse_num(parts[1], text),
    patch: parse_num(parts[2], text),
    pre,
  }
}

///|
fn cmp_int(a : Int64, b : Int64) -> Int32 {
  if a < b {
    -1
  } else if a > b {
    1
  } else {
    0
  }
}

///|
/// ASCII order, code unit by code unit; a prefix comes first.
fn cmp_ascii(a : String, b : String) -> Int32 {
  let n = if a.length() < b.length() { a.length() } else { b.length() }
  for i in 0..<n {
    if a[i] != b[i] {
      return if a[i] < b[i] { -1 } else { 1 }
    }
  }
  cmp_int(a.length().to_int64(), b.length().to_int64())
}

///|
fn compare_ident(a : String, b : String) -> Int32 {
  let an = all_digits(a)
  let bn = all_digits(b)
  if an && bn {
    // No leading zeros, so a longer numeral is larger.
    if a.length() != b.length() {
      cmp_int(a.length().to_int64(), b.length().to_int64())
    } else {
      cmp_ascii(a, b)
    }
  } else if an {
    -1
  } else if bn {
    1
  } else {
    cmp_ascii(a, b)
  }
}

///|
fn compare(a : Version, b : Version) -> Int32 {
  if a.major != b.major {
    return cmp_int(a.major, b.major)
  }
  if a.minor != b.minor {
    return cmp_int(a.minor, b.minor)
  }
  if a.patch != b.patch {
    return cmp_int(a.patch, b.patch)
  }
  if a.pre.length() == 0 || b.pre.length() == 0 {
    return cmp_int(b.pre.length().to_int64(), a.pre.length().to_int64())
  }
  let n = if a.pre.length() < b.pre.length() {
    a.pre.length()
  } else {
    b.pre.length()
  }
  for i in 0..<n {
    let c = compare_ident(a.pre[i], b.pre[i])
    if c != 0 {
      return c
    }
  }
  cmp_int(a.pre.length().to_int64(), b.pre.length().to_int64())
}

///|
fn release(major : Int64, minor : Int64, patch : Int64) -> Version {
  { major, minor, patch, pre: [], }
}

///|
fn parse_comparator(text : String) -> Array[Comparator] raise SemverError {
  let ops = ["^", "~", ">=", "<=", ">", "<", "="]
  let mut op = "="
  let mut rest = text
  for o in ops {
    if text.has_prefix(o) {
      op = o
      rest = text[o.length():].to_owned()
      break
    }
  }
  let v = parse_version(rest)
  if op == "^" || op == "~" {
    let upper = if op == "~" {
      release(v.major, v.minor + 1L, 0L)
    } else if v.major > 0L {
      release(v.major + 1L, 0L, 0L)
    } else if v.minor > 0L {
      release(0L, v.minor + 1L, 0L)
    } else {
      release(0L, 0L, v.patch + 1L)
    }
    return [
      { op: ">=", v, written: true, },
      { op: "<", v: upper, written: false, },
    ]
  }
  [{ op, v, written: true, }]
}

///|
fn test_one(c : Comparator, v : Version) -> Bool {
  let r = compare(v, c.v)
  match c.op {
    "=" => r == 0
    ">" => r > 0
    ">=" => r >= 0
    "<" => r < 0
    _ => r <= 0
  }
}

///|
fn parse_range(range : String) -> Array[Array[Comparator]] raise SemverError {
  let sets = []
  let text = range
  let pieces = []
  let mut start = 0
  let mut i = 0
  while i < text.length() {
    if i + 1 < text.length() && text[i] == 124 && text[i + 1] == 124 {
      pieces.push(text[start:i].to_owned())
      i += 2
      start = i
    } else {
      i += 1
    }
  }
  pieces.push(text[start:].to_owned())
  for piece in pieces {
    let set = []
    for part in split_on(piece, 32) {
      if part.length() > 0 {
        for c in parse_comparator(part) {
          set.push(c)
        }
      }
    }
    if set.length() == 0 {
      raise SemverError("empty comparator set in \{range}")
    }
    sets.push(set)
  }
  sets
}

///|
/// Reports whether `version` satisfies `range`. See SPEC.md.
pub fn satisfies(version : String, range : String) -> Bool raise SemverError {
  let v = parse_version(version)
  let sets = parse_range(range)
  for set in sets {
    if !set.iter().all(c => test_one(c, v)) {
      continue
    }
    if v.pre.length() == 0 {
      return true
    }
    if set
      .iter()
      .any(c => {
        c.written &&
        c.v.pre.length() > 0 &&
        c.v.major == v.major &&
        c.v.minor == v.minor &&
        c.v.patch == v.patch
      }) {
      return true
    }
  }
  false
}
