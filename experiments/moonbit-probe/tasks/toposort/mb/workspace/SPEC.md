# Task ordering

`topo_sort(deps)` orders tasks so that every task comes after the tasks it depends on.

```moonbit
pub fn topo_sort(deps : Map[String, Array[String]]) -> Array[String] raise CycleError
```

`deps[task]` lists the tasks that must come before `task`.

## Result

- Every task appears exactly once. That includes every key of `deps` and every task named in a dependency list, even if it isn't a key.
- If `a` is in `deps[b]`, then `a` comes before `b`.
- When more than one task could come next, take the one whose name sorts first, comparing names code unit by code unit (UTF-16): the first position where they differ decides, and a name that is a prefix of another comes first. This makes the order unique: `{ "c": [], "b": [], "a": ["c"] }` gives `["b", "c", "a"]`.
- A task listed more than once in the same dependency list counts once.
- Task names are arbitrary strings.

## Cycles

If the dependencies contain a cycle, there is no valid order. Raise a `CycleError` (declared in `toposort.mbt`; keep its declaration as it is).

Its payload, `remaining`, lists every task that couldn't be placed: the tasks on a cycle, and every task that depends on one directly or indirectly, sorted in the same order as above. A task that depends on itself is a cycle.

For example, `{ "a": ["b"], "b": ["a"], "c": ["a"], "d": [] }` raises a `CycleError` whose `remaining` is `["a", "b", "c"]`.
