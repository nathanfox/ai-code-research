## `FakeTimeProvider`: a disposed timer still fires

We use `FakeTimeProvider` to test a component that restarts its timeout with `ITimer.Change` on one thread and disposes the timer on another when the work is done. The two calls can happen at the same time.

Occasionally, after both calls have returned, the next `Advance` does one of these:

- It runs the callback of the timer, although the timer is disposed.
- It throws a `NullReferenceException`.

**Expected:** once `Change` and `Dispose` have both returned, the timer never fires again, and `Advance` doesn't throw.
