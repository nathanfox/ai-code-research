## Circuit breakers that share a manual control end up in different states

Several of our pipelines share one `CircuitBreakerManualControl`, so that we can take a dependency out of service with one call. Both our operators and an automatic health check use it. Their `IsolateAsync` and `CloseAsync` calls sometimes overlap, and now and then three or more do.

After such an overlap, we occasionally see one of these, and it stays that way until the next command:

- Some of the circuit breakers are isolated and others are closed.
- The existing circuit breakers are all closed, but a pipeline that we build later with the same control starts out isolated, or the other way round.

We have also seen this with a single command: a pipeline was being built while we called `CloseAsync` on an isolated control. The call finished, but the new pipeline stayed isolated.

**Expected:** once all calls have returned, all circuit breakers that share the control are in the same state, and a pipeline built later starts in that state too. If the only command was `CloseAsync`, they are all closed, including those in a pipeline that was being built at the time.
