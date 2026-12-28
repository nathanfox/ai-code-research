## Stopping the host sometimes throws `AlreadyClosedException`

With `EnableDeadLetterQueueRecovery()` on the RabbitMQ transport, stopping the host sometimes throws:

```
RabbitMQ.Client.Exceptions.AlreadyClosedException: Already closed: The AMQP operation was interrupted:
AMQP close-reason, initiated by Application, code=200, text='Goodbye', classId=0, methodId=0
```

If we remove that one call from the configuration, it never happens.

We mostly see it in our integration tests. There, the application's own shutdown and the teardown of the test fixture both call `StopAsync` on the same host, at about the same time.

**Expected:** `StopAsync` doesn't throw, also when it is called twice at the same time. Once both calls have returned, the connection to RabbitMQ is closed.
