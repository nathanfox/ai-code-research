## Disposing a `BoundedOrderedCommandScheduler` twice at once sometimes throws

We are stress testing `BoundedOrderedCommandScheduler` directly. In one of the scenarios, a fatal error has already stopped the scheduler (`Fault`), and then two threads call `DisposeAsync` on it at the same time. Occasionally one of the calls throws:

```
System.ObjectDisposedException: The CancellationTokenSource has been disposed.
```

**Expected:** `DisposeAsync` can be called any number of times, also at the same time, without an exception. Once the calls have returned, the scheduler is stopped.
