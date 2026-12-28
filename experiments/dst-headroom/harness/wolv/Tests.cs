using System.Runtime.CompilerServices;
using Microsoft.Coyote.Runtime;
using Microsoft.Coyote.Specifications;
using Microsoft.Coyote.SystematicTesting;
using Microsoft.Extensions.Logging;
using Wolverine.Configuration;
using Wolverine.Runtime;
using Wolverine.Runtime.Routing;
using Wolverine.Transports;
using Wolverine.Transports.Sending;

public record FirstMessage;
public record SecondMessage;

public static class WolverineTests
{
    // #6524: two conventions share an endpoint, each for its own message type. Three first sends overlap, two of them of the same type,
    // while a fourth caller reads the subscriptions. As in Wolverine itself, every send goes through the conventions one after the other.
    // Nothing may throw, and each message type must end up with exactly one subscription.
    [Test]
    public static async Task FirstRoutesThroughConventions()
    {
        var transport = new RacingTransport(); // the conventions only pass the runtime on, so it can be null here
        IMessageRoutingConvention[] conventions =
        [
            new RacingConvention(transport).IncludeTypes(type => type == typeof(FirstMessage)),
            new RacingConvention(transport).IncludeTypes(type => type == typeof(SecondMessage)),
        ];
        void Send(Type type) { foreach (var convention in conventions) convention.PreregisterSenders([type], null!); }
        await Task.WhenAll(
            Task.Run(() => Send(typeof(FirstMessage))),
            Task.Run(() => Send(typeof(SecondMessage))),
            Task.Run(() => Send(typeof(FirstMessage))),
            Task.Run(() => transport.Shared.ShouldSendMessage(typeof(SecondMessage))));
        var all = transport.Shared.Subscriptions.ToArray();
        foreach (var type in new[] { typeof(FirstMessage), typeof(SecondMessage) })
            Specification.Assert(all.Count(x => x.Matches(type)) == 1, "expected one subscription for {0}, found {1}", type.Name, all.Count(x => x.Matches(type)));
    }

    // #6524: the same writes while a caller goes through the endpoint's subscriptions. It may see any of them, but must not throw.
    // The test enumerates itself because on .NET 10, Any() over a List doesn't notice changes and Coyote can't pause inside it.
    [Test]
    public static async Task ReadWhileConventionsAdd()
    {
        var transport = new RacingTransport();
        IMessageRoutingConvention convention = new RacingConvention(transport);
        await Task.WhenAll(
            Task.Run(() => convention.PreregisterSenders([typeof(FirstMessage), typeof(SecondMessage)], null!)),
            Task.Run(() =>
            {
                foreach (var subscription in transport.Shared.Subscriptions)
                {
                    SchedulingPoint.Interleave();
                    Specification.Assert(subscription is not null, "an empty slot in the list");
                }
            }));
    }

    // #6525: two first uses at once must share one registry, or a message remembered in the other one can't be cancelled.
    [Test]
    public static async Task FirstNativeScheduledSends()
    {
        var runtime = (WolverineRuntime)RuntimeHelpers.GetUninitializedObject(typeof(WolverineRuntime)); // the registry needs nothing from it yet
        var registries = await Task.WhenAll(Task.Run(() => runtime.NativeScheduled), Task.Run(() => runtime.NativeScheduled));
        Specification.Assert(ReferenceEquals(registries[0], registries[1]), "two registries were built");
    }
}

// The rest follows upstream's regression test for #6524.
public class FakeEndpoint(Uri uri, EndpointRole role) : Endpoint(uri, role), IBrokerEndpoint
{
    public ValueTask<bool> CheckAsync() => throw new NotSupportedException();
    public ValueTask TeardownAsync(ILogger logger) => throw new NotSupportedException();
    public ValueTask SetupAsync(ILogger logger) => throw new NotSupportedException();
    public override ValueTask<IListener> BuildListenerAsync(IWolverineRuntime runtime, IReceiver receiver) => throw new NotSupportedException();
    protected override ISender CreateSender(IWolverineRuntime runtime) => throw new NotSupportedException();
}

public class RacingTransport() : BrokerTransport<FakeEndpoint>("racing", "Racing", ["racing"])
{
    public FakeEndpoint Shared { get; } = new(new Uri("racing://shared"), EndpointRole.Application);
    protected override IEnumerable<FakeEndpoint> endpoints() => [Shared];
    protected override FakeEndpoint findEndpointByUri(Uri uri) => Shared;
    public override Uri ResourceUri { get; } = new("racing://transport");
    public override ValueTask ConnectAsync(IWolverineRuntime runtime) => ValueTask.CompletedTask;
    public override IEnumerable<PropertyColumn> DiagnosticColumns() => [];
}

public class RacingSubscriber : IDelayedEndpointConfiguration { public void Apply() { } }

public class RacingConvention : MessageRoutingConvention<RacingTransport, FakeEndpoint, RacingSubscriber, RacingConvention>
{
    public RacingConvention(RacingTransport transport) { BoundTransport = transport; OnlyApplyToOutboundMessages(); }
    protected override (FakeEndpoint, Endpoint) FindOrCreateListenerForIdentifier(string identifier, RacingTransport transport, Type messageType) => throw new NotSupportedException();
    protected override (FakeEndpoint, Endpoint) FindOrCreateListenerForIdentifierUsingSeparatedHandler(string identifier, RacingTransport transport, Type messageType, Type handlerType) => throw new NotSupportedException();
    protected override (RacingSubscriber, Endpoint) FindOrCreateSubscriber(string identifier, RacingTransport transport) => (new RacingSubscriber(), transport.Shared);
}
