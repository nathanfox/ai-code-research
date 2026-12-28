## Two `ConcurrentHashSet`s that are combined with each other hang

Two threads each merge the other's set into their own:

```cs
// Thread 1
a.UnionWith(b);

// Thread 2
b.UnionWith(a);
```

Occasionally neither call returns, and we have to restart the process. It isn't only `UnionWith`: the other methods that take a second collection, such as `ExceptWith`, `IsSubsetOf` or `SetEquals`, can hang in the same way.

**Expected:** every method that takes a second collection finishes, also when that collection is another `ConcurrentHashSet` that is being combined with this one at the same time. After the two calls above, each set also contains the elements that the other one had before.
