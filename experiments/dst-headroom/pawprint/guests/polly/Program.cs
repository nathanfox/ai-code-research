// The same scenario as harness/polly/Tests.cs. Exit code 1 = the breakers disagree.
using Polly;
using Polly.CircuitBreaker;

static CircuitBreakerStateProvider Build(CircuitBreakerManualControl control)
{
    var state = new CircuitBreakerStateProvider();
    new ResiliencePipelineBuilder()
        .AddCircuitBreaker(new CircuitBreakerStrategyOptions { ManualControl = control, StateProvider = state })
        .Build();
    return state;
}

var control = new CircuitBreakerManualControl();
var a = Build(control);
var b = Build(control);
await Task.WhenAll(Task.Run(() => control.IsolateAsync()), Task.Run(() => control.CloseAsync()));
var fresh = Build(control);
if (a.CircuitState == b.CircuitState && a.CircuitState == fresh.CircuitState) return 0;
Console.WriteLine($"breakers disagree: a={a.CircuitState} b={b.CircuitState} new={fresh.CircuitState}");
return 1;
