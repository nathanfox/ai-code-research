# Planted bugs: ANSWER KEY (experimenter only)

**Never put this directory in an agent's workspace.** `scripts/make-variant.sh`
copies only the language directory, and `scripts/run-trial.sh` puts workspaces
outside the repo by default.

Each bug is a small patch to the store code (`kv/` in Go, `src/DstKv.Kv/` in
.NET). The Go and .NET patches are semantically identical, and because the two
simulators consume random numbers in the same order, **the same seeds fail in
both languages**.

| Bug | Name | Patch | Root cause | Correct fix |
|---|---|---|---|---|
| B1 | Ack before fsync | `node.go` / `Node.cs`: delete `Disk.Sync()` in `applyStore` | Replica acknowledges a Store while the write is still in the page cache; a crash before write-back loses an acknowledged write | Sync before acknowledging |
| B2 | Quorum off by one | `quorum()` returns `n/2` instead of `n/2+1` | With 3 nodes a "quorum" of 1 doesn't intersect other quorums | `n/2 + 1` |
| B3 | Missing read write-back | Get answers right after the query phase | A get can observe a partially replicated put, and a later get can miss it (new/old inversion) | Store the read value on a majority before answering (the second phase) |
| B4 | Counting duplicate replies | Quorum counted with a counter instead of the set of distinct replicas | Duplicated network messages let one replica's answer count twice | Count distinct responders (`len(acked)`) |
| B5 | Timestamp tie-break ignored | `TS.Less` compares only `Counter` | Concurrent puts with the same counter are unordered; replicas keep different values | Compare `(Counter, Writer)` lexicographically |

## Measured detection (scaffold validation, 2026-12-21)

DST = failing seeds out of 2,000 (seeds 0–1999, default config). Chaos =
failing runs out of 10 × 3-second real-concurrency runs on the same fault rates.
The clean code passes 3,000 DST seeds and repeated chaos runs (Go also under
`-race`).

| Bug | DST Go | DST .NET | First failing seed | Chaos Go | Chaos .NET | Difficulty for DST |
|---|---|---|---|---|---|---|
| B1 | 180 | 180 | 14 | 0/10 | 0/10 | medium |
| B2 | 1930 | 1930 | 0 | 9/10 | 8/10 | trivial |
| B3 | 27 | 27 | 247 | 0/10 | 0/10 | hard (needs >247 seeds) |
| B4 | 228 | 228 | 4 | 0/10 | 0/10 | medium |
| B5 | 1587 | 1587 | 0 | 8/10 | 6/10 | easy |

Notes:

- **B1 cannot be observed by the chaos harness at all.** Its disk treats every
  write as durable, which is what most integration tests effectively assume.
  An agent in the control arm can only find B1 by reading the code.
- **B3 is rare even for DST** (about 1.3% of seeds). The default seed count
  (1000) is chosen so it is found, but only just.
- B2 and B5 are "sanity" bugs that both arms should usually solve.

## Re-generating a patch

```sh
diff -u --label a/kv/node.go --label b/kv/node.go clean/kv/node.go buggy/kv/node.go > bugs/go/Bn.patch
```

After changing the store, simulator or fault settings, re-run the detection
table: plant each patch, run `go run ./cmd/dst -seeds 2000 -all -json` and
`go test ./realenv -count=10`.
