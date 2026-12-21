// Command dst runs the deterministic simulator over many seeds.
//
//	go run ./cmd/dst                       # seeds 0..999
//	go run ./cmd/dst -start 1000 -seeds 50 # seeds 1000..1049
//	go run ./cmd/dst -seed 42 -trace       # replay one seed, print the full trace
//
// The exit status is 1 if any seed finds a violation.
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"runtime"
	"sync"

	"dstraft/sim"
)

func main() {
	start := flag.Uint64("start", 0, "first seed")
	seeds := flag.Int("seeds", 1000, "number of seeds to run")
	one := flag.Int64("seed", -1, "run only this seed (replay)")
	trace := flag.Bool("trace", false, "print the full trace of the run (with -seed)")
	duration := flag.Int64("duration", 0, "override simulated workload duration in ms")
	asJSON := flag.Bool("json", false, "print a JSON summary instead of text")
	workers := flag.Int("workers", runtime.NumCPU(), "parallel simulations")
	keepGoing := flag.Bool("all", false, "keep running after the first failing seed")
	flag.Parse()

	cfg := sim.DefaultConfig()
	if *duration > 0 {
		cfg.DurationMs = *duration
	}

	if *one >= 0 {
		if *trace {
			cfg.TraceLimit = 0
		}
		r := sim.Run(uint64(*one), cfg)
		if *trace || r.Violation != nil {
			for _, line := range r.Trace {
				fmt.Println(line)
			}
		}
		report(r)
		if r.Violation != nil {
			os.Exit(1)
		}
		return
	}

	results := make([]*sim.Result, *seeds)
	var mu sync.Mutex
	stop := false
	var wg sync.WaitGroup
	next := make(chan int)
	for w := 0; w < *workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range next {
				r := sim.Run(*start+uint64(i), cfg)
				mu.Lock()
				results[i] = &r
				if r.Violation != nil && !*keepGoing {
					stop = true
				}
				mu.Unlock()
			}
		}()
	}
	for i := 0; i < *seeds; i++ {
		mu.Lock()
		s := stop
		mu.Unlock()
		if s {
			break
		}
		next <- i
	}
	close(next)
	wg.Wait()

	var failing []uint64
	ran, ops := 0, 0
	var first *sim.Result
	for _, r := range results {
		if r == nil {
			continue
		}
		ran++
		ops += r.Stats.Total
		if r.Violation != nil {
			failing = append(failing, r.Seed)
			if first == nil {
				first = r
			}
		}
	}

	if *asJSON {
		out := map[string]any{"seeds_run": ran, "ops": ops, "failing_seeds": failing}
		if first != nil {
			out["first_violation"] = first.Violation.String()
		}
		json.NewEncoder(os.Stdout).Encode(out)
	} else {
		fmt.Printf("ran %d seeds (%d client operations), %d failing\n", ran, ops, len(failing))
		if first != nil {
			fmt.Printf("\nlowest failing seed: %d\n", first.Seed)
			fmt.Printf("%s\n", first.Violation)
			fmt.Printf("\nreplay with: go run ./cmd/dst -seed %d -trace\n", first.Seed)
		}
	}
	if len(failing) > 0 {
		os.Exit(1)
	}
}

func report(r sim.Result) {
	fmt.Printf("seed %d: %d events, %d ops (%d ok, %d timed out), %d leaders elected, ended at %dms, trace hash %016x\n",
		r.Seed, r.Events, r.Stats.Total, r.Stats.OK, r.Stats.Indeterminate, r.Stats.Leaders, r.EndMs, r.TraceHash)
	if r.Violation != nil {
		fmt.Printf("VIOLATION %s\n", r.Violation)
	} else {
		fmt.Println("ok")
	}
}
