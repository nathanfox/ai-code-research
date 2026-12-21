// Runs the deterministic simulator over many seeds.
//
//   dotnet run --project src/DstKv.Dst                          # seeds 0..999
//   dotnet run --project src/DstKv.Dst -- --start 1000 --seeds 50
//   dotnet run --project src/DstKv.Dst -- --seed 42 --trace     # replay one seed with full trace
//
// Exit status is 1 if any seed finds a violation.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using DstKv.Sim;

var opts = Options.Parse(args);
var config = new SimConfig();
if (opts.DurationMs > 0)
{
    config = config with { DurationMs = opts.DurationMs };
}

if (opts.Seed is { } one)
{
    if (opts.Trace)
    {
        config = config with { TraceLimit = 0 };
    }
    var r = Simulator.Run(one, config);
    if (opts.Trace || r.Violation != null)
    {
        foreach (var line in r.Trace)
        {
            Console.WriteLine(line);
        }
    }
    Console.WriteLine($"seed {r.Seed}: {r.Events} events, {r.Stats.Total} ops ({r.Stats.Ok} ok, {r.Stats.Indeterminate} timed out), ended at {r.EndMs}ms, trace hash {r.TraceHash:x16}");
    Console.WriteLine(r.Violation != null ? $"VIOLATION {r.Violation}" : "ok");
    return r.Violation != null ? 1 : 0;
}

var results = new SimResult[opts.Seeds];
Parallel.For(0, opts.Seeds, new ParallelOptions { MaxDegreeOfParallelism = Environment.ProcessorCount },
    i => results[i] = Simulator.Run(opts.Start + (ulong)i, config));
var failing = results.Where(r => r.Violation != null).ToList();
var first = failing.FirstOrDefault();

if (opts.Json)
{
    var summary = new Dictionary<string, object?>
    {
        ["seeds_run"] = results.Length,
        ["ops"] = results.Sum(r => r.Stats.Total),
        ["failing_seeds"] = failing.Select(r => r.Seed).ToList(),
        ["first_violation"] = first?.Violation?.ToString(),
    };
    Console.WriteLine(JsonSerializer.Serialize(summary));
}
else
{
    Console.WriteLine($"ran {results.Length} seeds ({results.Sum(r => r.Stats.Total)} client operations), {failing.Count} failing");
    if (first != null)
    {
        Console.WriteLine($"\nlowest failing seed: {first.Seed}");
        Console.WriteLine(first.Violation);
        Console.WriteLine($"\nreplay with: dotnet run --project src/DstKv.Dst -- --seed {first.Seed} --trace");
    }
}
return failing.Count > 0 ? 1 : 0;

internal sealed record Options(ulong Start, int Seeds, ulong? Seed, bool Trace, long DurationMs, bool Json)
{
    public static Options Parse(string[] args)
    {
        var o = new Options(0, 1000, null, false, 0, false);
        for (var i = 0; i < args.Length; i++)
        {
            string Next() => i + 1 < args.Length ? args[++i] : throw new ArgumentException($"{args[i]} needs a value");
            o = args[i] switch
            {
                "--start" => o with { Start = ulong.Parse(Next()) },
                "--seeds" => o with { Seeds = int.Parse(Next()) },
                "--seed" => o with { Seed = ulong.Parse(Next()) },
                "--trace" => o with { Trace = true },
                "--duration" => o with { DurationMs = long.Parse(Next()) },
                "--json" => o with { Json = true },
                _ => throw new ArgumentException($"unknown argument {args[i]}"),
            };
        }
        return o;
    }
}
