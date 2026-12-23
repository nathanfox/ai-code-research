///|
/// Raised when the dependencies contain a cycle. The payload is `remaining`:
/// every task that couldn't be placed, sorted. See SPEC.md.
pub(all) suberror CycleError {
  CycleError(Array[String])
}

///|
/// Code unit by code unit; the first difference decides; a prefix comes first.
fn lex(a : String, b : String) -> Int32 {
  let n = if a.length() < b.length() { a.length() } else { b.length() }
  for i in 0..<n {
    if a[i] != b[i] {
      return if a[i] < b[i] { -1 } else { 1 }
    }
  }
  a.length() - b.length()
}

///|
/// Orders tasks so each comes after its dependencies. See SPEC.md.
pub fn topo_sort(
  deps : Map[String, Array[String]],
) -> Array[String] raise CycleError {
  let before : Map[String, Map[String, Bool]] = Map([]) // task -> tasks it waits for
  let after : Map[String, Map[String, Bool]] = Map([]) // task -> tasks waiting for it
  let node = fn(t : String) {
    if !before.contains(t) {
      before[t] = Map([])
      after[t] = Map([])
    }
  }
  for task, ds in deps {
    node(task)
    for d in ds {
      node(d)
      before.get(task).unwrap()[d] = true
      after.get(d).unwrap()[task] = true
    }
  }
  let waiting : Map[String, Int32] = Map([])
  for t, s in before {
    waiting[t] = s.length()
  }
  let ready = []
  for t, n in waiting {
    if n == 0 {
      ready.push(t)
    }
  }
  let out = []
  while ready.length() > 0 {
    let mut best = 0
    for i in 1..<ready.length() {
      if lex(ready[i], ready[best]) < 0 {
        best = i
      }
    }
    let t = ready.remove(best)
    out.push(t)
    for u, _ in after.get(t).unwrap() {
      let n = waiting.get(u).unwrap() - 1
      waiting[u] = n
      if n == 0 {
        ready.push(u)
      }
    }
  }
  if out.length() < before.length() {
    let placed : Map[String, Bool] = Map([])
    for t in out {
      placed[t] = true
    }
    let remaining = []
    for t, _ in before {
      if !placed.contains(t) {
        remaining.push(t)
      }
    }
    remaining.sort_by(lex)
    raise CycleError(remaining)
  }
  out
}
