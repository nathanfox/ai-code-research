using System.Reflection;
using System.Runtime.CompilerServices;
using Garnet.common;
using Garnet.server;
using Garnet.server.Lua;
using Microsoft.Coyote.SystematicTesting;

public static class GarnetTests
{
    // PR 2467, the race only: a script ends just as the timeout thread asks for it to be stopped. The request must not throw.
    [Test]
    public static async Task TimeoutWhileScriptEnds()
    {
        // A real cache needs a whole server. Only its timeout bookkeeping matters here, so just those fields are set.
        // The runner has no Lua state, which RequestTimeout handles as "already closed".
        var cache = (SessionScriptCache)RuntimeHelpers.GetUninitializedObject(typeof(SessionScriptCache));
        Set(cache, "scriptRunMonitor", new ActiveWorkerMonitor());
        using var manager = new LuaTimeoutManager(TimeSpan.FromSeconds(1));
        Set(cache, "timeoutRegistration", manager.RegisterForTimeout(cache));
        var runner = (LuaRunner)RuntimeHelpers.GetUninitializedObject(typeof(LuaRunner));
        cache.StartRunningScript(runner);
        await Task.WhenAll(Task.Run(() => cache.StopRunningScript()), Task.Run(() => cache.RequestTimeout(1)));
        GC.SuppressFinalize(runner);
    }

    static void Set(object target, string field, object value) =>
        target.GetType().GetField(field, BindingFlags.Instance | BindingFlags.NonPublic)!.SetValue(target, value);
}
