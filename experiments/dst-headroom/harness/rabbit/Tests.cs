using System.Reflection;
using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;
using Microsoft.Extensions.Logging.Abstractions;
using RabbitMQ.Client;
using RabbitMQ.Client.Events;
using RabbitMQ.Client.Exceptions;
using Wolverine.RabbitMQ.Internal;
using Wolverine.Runtime;

public static class RabbitTests
{
    // #5314: the host is stopped twice at once. Neither stop may throw, and the connection must be closed.
    [Test]
    public static async Task StopTwiceAtOnce()
    {
        var broker = new Broker();
        var listener = new DeadLetterQueueListener(new RabbitMqTransport(), DispatchProxy.Create<IWolverineRuntime, Fake>(),
            new DeadLetterQueueRecoverySettings(), NullLogger<DeadLetterQueueListener>.Instance);
        Set(listener, "_channel", Fake.Of<IChannel>(broker, isChannel: true));
        Set(listener, "_connection", Fake.Of<IConnection>(broker, isChannel: false));
        await Task.WhenAll(Task.Run(() => listener.StopAsync(default)), Task.Run(() => listener.StopAsync(default)));
        Specification.Assert(!broker.ConnectionOpen, "the connection was left open"); // closing it closes its channels too
    }

    static void Set(object target, string field, object value) =>
        target.GetType().GetField(field, BindingFlags.Instance | BindingFlags.NonPublic)!.SetValue(target, value);
}

// What the client does, as far as closing goes: closing a channel takes a round trip, and fails if its connection closed meanwhile.
// With abort (AbortAsync), the client swallows that failure.
public class Broker
{
    readonly object _gate = new();
    bool _connectionOpen = true;
    public bool ConnectionOpen { get { lock (_gate) return _connectionOpen; } }

    public async Task CloseChannelAsync(bool abort)
    {
        await Task.Yield();
        if (!ConnectionOpen && !abort) throw new AlreadyClosedException(new ShutdownEventArgs(ShutdownInitiator.Application, 200, "Goodbye"));
    }

    public async Task CloseConnectionAsync()
    {
        await Task.Yield();
        CloseConnection();
    }

    public void CloseConnection() { lock (_gate) _connectionOpen = false; }
}

public class Fake : DispatchProxy
{
    Broker? _broker;
    bool _isChannel;

    public static T Of<T>(Broker broker, bool isChannel) where T : class
    {
        var proxy = Create<T, Fake>();
        ((Fake)(object)proxy)._broker = broker;
        ((Fake)(object)proxy)._isChannel = isChannel;
        return proxy;
    }

    object? Dispose() { if (!_isChannel) _broker!.CloseConnection(); return null; }
    ValueTask DisposeAsync() { Dispose(); return ValueTask.CompletedTask; }

    protected override object? Invoke(MethodInfo? method, object?[]? args) => method!.Name switch
    {
        "CloseAsync" => _isChannel ? _broker!.CloseChannelAsync(abort: args!.OfType<bool>().Single()) : _broker!.CloseConnectionAsync(),
        "get_IsOpen" => _broker!.ConnectionOpen,
        "Dispose" => Dispose(),
        "DisposeAsync" => DisposeAsync(),
        _ => throw new NotSupportedException(method.Name),
    };
}
