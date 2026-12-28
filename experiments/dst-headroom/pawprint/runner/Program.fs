// Sweeps scheduler seeds over one guest program. Based on docs/user/ in WoofWare.PawPrint (MIT).
// usage: Runner <guest.dll> <first seed> <count> [guest args...]
open System
open System.Collections.Immutable
open System.Diagnostics
open System.IO
open Microsoft.Extensions.Logging
open Microsoft.Extensions.Logging.Abstractions
open WoofWare.DotnetRuntimeLocator
open WoofWare.PawPrint

let ending (runEnd : RunEnd) : string * string =
    match runEnd with
    | RunEnd.Ended (RunOutcome.NormalExit (state, _, _))
    | RunEnd.Ended (RunOutcome.ProcessExit (state, _, _)) ->
        (if state.LatchedExitCode = 0 then "ok" else "BUG"), $"exit code %d{state.LatchedExitCode}"
    | RunEnd.Ended (RunOutcome.GuestUnhandledException (state, _, exn, _)) ->
        "EXCEPTION", (UnhandledExceptionReport.describe state exn).Split('\n').[0]
    | RunEnd.Ended (RunOutcome.Aborted (_, _, fatal, _)) -> "ABORTED", $"%O{fatal.Code}"
    | RunEnd.Ended (RunOutcome.SignalTerminated (_, signal, _)) -> "SIGNAL", $"%O{signal}"
    | RunEnd.Deadlocked (_, stuck) -> "DEADLOCK", (GuestLocation.renderThreads stuck).Replace('\n', ' ')

let clip (s : string) = if s.Length > 260 then s.Substring (0, 260) else s

[<EntryPoint>]
let main argv =
    let dll, first, count, args = argv.[0], uint64 argv.[1], int argv.[2], List.ofArray argv.[3..]
    let lf = NullLoggerFactory.Instance :> ILoggerFactory
    let dirs = DotnetRuntime.SelectForDll dll |> ImmutableArray.CreateRange
    let platform =
        NativeRuntimePlatform.ofRuntimeDirs lf dirs |> NativeRuntimePlatform.platform |> Result.defaultWith failwith
    let guest =
        { GuestConfig.Default dirs with
            Argv = args
            Kernel = { KernelConfig.Default with UnixPlatform = platform ; Environment = [] ; ProcessorCount = 4 }
        }
    printfn "runtime dirs: %s" (String.Join (" ", dirs))
    use pe = new FileStream (dll, FileMode.Open, FileAccess.Read)
    let sw = Stopwatch.StartNew ()
    match Program.runToFirstFork lf (Some dll) pe guest with
    | Program.PrefixOutcome.NeverForked runEnd -> printfn "NEVER FORKED: %A" (ending runEnd) ; 3
    | Program.PrefixOutcome.ForkedAt snapshot ->
        printfn "startup %.1f s" sw.Elapsed.TotalSeconds
        sw.Restart ()
        let results =
            [| 0 .. count - 1 |]
            |> Array.Parallel.map (fun i ->
                let seed = first + uint64 i
                let kind, detail =
                    try Program.resumeFork lf (Some seed) snapshot |> Program.pumpPrepared lf (lf.CreateLogger "s") |> ending
                    with e -> "TOOL-FAILURE", $"%s{e.GetType().Name}: %s{e.Message}"
                seed, kind, clip (detail.Replace ('\n', ' ')))
        for seed, kind, detail in results do
            if kind <> "ok" then printfn "SEED\t%d\t%s\t%s" seed kind detail
        for kind, rs in results |> Array.groupBy (fun (_, k, _) -> k) do
            let seeds = rs |> Array.map (fun (s, _, _) -> s)
            printfn "%s: %d of %d, first seeds %A" kind rs.Length count (Array.truncate 5 seeds)
            for d, n in rs |> Array.countBy (fun (_, _, d) -> d) |> Array.sortByDescending snd |> Array.truncate 3 do printfn "    %dx %s" n d
        printfn "sweep %.1f s" sw.Elapsed.TotalSeconds
        0
