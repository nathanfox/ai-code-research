using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;
using Polly;
using Polly.CircuitBreaker;

public static class PollyTests
{
    static CircuitBreakerStateProvider Build(CircuitBreakerManualControl control)
    {
        var state = new CircuitBreakerStateProvider();
        new ResiliencePipelineBuilder()
            .AddCircuitBreaker(new CircuitBreakerStrategyOptions { ManualControl = control, StateProvider = state })
            .Build();
        return state;
    }

    // Two breakers share a control; isolate and close overlap. Either order is fine, but all breakers,
    // and a pipeline built afterwards, must agree.
    [Test]
    public static async Task IsolateAndCloseAgree()
    {
        var control = new CircuitBreakerManualControl();
        var a = Build(control);
        var b = Build(control);
        var t1 = Task.Run(() => control.IsolateAsync());
        var t2 = Task.Run(() => control.CloseAsync());
        await Task.WhenAll(t1, t2);
        var fresh = Build(control);
        Specification.Assert(a.CircuitState == b.CircuitState && a.CircuitState == fresh.CircuitState,
            $"breakers disagree: a={a.CircuitState} b={b.CircuitState} new={fresh.CircuitState}");
    }

    // The same with a third command, so that applying the newest command again only once is not enough.
    [Test]
    public static async Task ThreeCommandsAgree()
    {
        var control = new CircuitBreakerManualControl();
        var a = Build(control);
        var b = Build(control);
        await Task.WhenAll(Task.Run(() => control.IsolateAsync()), Task.Run(() => control.CloseAsync()), Task.Run(() => control.IsolateAsync()));
        var fresh = Build(control);
        Specification.Assert(a.CircuitState == b.CircuitState && a.CircuitState == fresh.CircuitState,
            $"breakers disagree: a={a.CircuitState} b={b.CircuitState} new={fresh.CircuitState}");
    }

    // A pipeline is built while an isolated control is closed. Whichever comes first, it ends up closed.
    [Test]
    public static async Task BuildWhileClosing()
    {
        var control = new CircuitBreakerManualControl(isIsolated: true);
        var a = Build(control);
        var build = Task.Run(() => Build(control));
        await Task.WhenAll(build, Task.Run(() => control.CloseAsync()));
        var b = await build;
        Specification.Assert(a.CircuitState == CircuitState.Closed && b.CircuitState == CircuitState.Closed,
            $"not closed: a={a.CircuitState} new={b.CircuitState}");
    }
}
