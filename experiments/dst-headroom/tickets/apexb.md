## A query that starts while its connection is being closed sometimes never finishes

In our service, one task sometimes disposes a `PgConnection` while another task is just starting a query on it. We are prepared for that query to fail. But occasionally its `await` never returns: there is no result and no exception, however long we wait.

**Expected:** every query that was started before or during `DisposeAsync` finishes, either with its result or with an `ObjectDisposedException`. That includes queries that are still running when the connection is closed.
