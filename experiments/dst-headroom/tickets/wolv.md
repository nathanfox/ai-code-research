## Sending a message type for the first time sometimes throws

Our application is put together from modules, and two of them set up conventional routing for RabbitMQ. Each one covers its own message types, and both send to the same exchange:

```cs
// Orders module. The billing module does the same for its own types.
opts.UseRabbitMq().UseConventionalRouting(x => x
    .IncludeTypes(type => type.Assembly == typeof(OrdersModule).Assembly)
    .ExchangeNameForSending(_ => "events"));
```

Shortly after startup, many message types are sent for the first time, from several threads at once. Occasionally:

- Sending a message throws a `NullReferenceException` from inside Wolverine.
- Our status page, which goes through the endpoints and lists the `Subscriptions` of each one, fails with `InvalidOperationException: Collection was modified; enumeration operation may not execute.`

**Expected:** any number of message types can be sent for the first time at once without an exception. An endpoint's subscriptions can be read at any time, also while messages are being sent. Afterwards, each message type that is routed to the endpoint is listed there exactly once.
