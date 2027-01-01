# 04: Runtimes, Hosting, and Portability

- **Question:** How do we get a runtime that supports many OS platforms, is easy to host, and is safe to run agent-written code on?
- **Short answer:** **WebAssembly components (WASI 0.3)** are the strongest candidate for a portable, sandboxed-by-default target. Around them sit three complementary ideas: **lightweight isolates** for per-request agent code, **microVMs** for full-OS agent workspaces, and **content-addressed / hermetic builds** (Unison, Nix) for reproducibility.

---

## 1. Requirements for an agent-era runtime

| Requirement | Why agents specifically need it |
|---|---|
| **Portable** (Linux/macOS/Windows/edge/browser) | Agents generate code for many targets; one artifact should run everywhere |
| **Sandboxed by default** | Agent code is untrusted until verified, and prompt injection is real |
| **Capability-scoped I/O** | Effects become explicit, auditable, and mockable for tests |
| **Fast cold start** | Agents run code thousands of times per task |
| **Deterministic mode** | Reproducible failures, simulation testing ([03](03-testing-as-agent-feedback-loop.md)) |
| **Hermetic builds** | "Works on my machine" costs an agent hours |
| **Polyglot interop** | Reuse existing libraries without the agent rewriting them |

---

## 2. WebAssembly + WASI + the Component Model

**Status (Dec 2026):** **WASI 0.3.0 shipped June 11, 2026**, adding native `async func`, `stream<T>`, and `future<T>` to the Component Model's canonical ABI. What the `wasi:io` package did is now part of the canonical ABI. The announcement says Wasmtime 46 ships it enabled by default, jco supports it in JS, and Rust has `wasip3` bindings. ([WASI 0.3 announcement](https://bytecodealliance.org/articles/WASI-0.3), [wasi.dev releases](https://wasi.dev/releases), [migration guide](https://component-model.bytecodealliance.org/design/migrating-to-p3.html), [road to CM 1.0](https://bytecodealliance.org/articles/the-road-to-component-model-1-0))

Why it fits agents:

- **Capability security by construction.** A component can only touch what it's handed through WIT interfaces. No ambient filesystem or network access.
- **WIT interfaces are typed contracts between components.** An agent can be given a WIT file as a precise spec of what to implement.
- **Polyglot.** Rust, Go, JS, Python, C#, and MoonBit can all target components and compose.
- **Portable.** The same `.wasm` runs on servers, edge, browsers, and embedded hosts.
- **Determinism is achievable.** Core Wasm is deterministic apart from a few well-defined exceptions (NaN bits, resource exhaustion, threads). Feed time, randomness, and I/O through capabilities and you can replay executions.

Weak spots: GC-language support is still maturing (wasm-gc), threads/shared memory in components are still evolving, debugging is rougher than native, and ecosystem libraries often assume POSIX.

### MoonBit: a language designed around this target

MoonBit is a Wasm-first, ML-influenced language (created by a former OCaml core contributor) with wasm, wasm-gc, JS, and native backends. It explicitly brands itself an **"AI-native"** toolchain and ships an agent. A 1.0 release was reported in Nov 2026. ([docs](https://docs.moonbitlang.com/en/latest/language/index.html), [The New Stack](https://thenewstack.io/moonbit-wasm-optimized-language-creates-less-code-than-rust/), [Pandaily](https://pandaily.com/idea-moonbit-1-0-programming-language-ai-agents), [design interview](https://deepengineering.substack.com/p/designing-for-ai-and-humans-with)). It's the closest existing thing to the "agent-native language + portable runtime" combo this repo is asking about, and worth a hands-on evaluation ([07](07-research-paths-and-experiments.md), Experiment E).

---

## 3. Isolates: per-request agent code

**Cloudflare Code Mode**: instead of making tool calls one at a time, the LLM writes a TypeScript program against an auto-generated typed API (built from MCP schemas). The program runs in a **V8 isolate** (Dynamic Workers). Cloudflare argues LLMs are better at writing code that calls tools than at calling tools directly, and that containers are too heavy for per-user agent code. (Experimental.) ([blog](https://blog.cloudflare.com/code-mode/), [Dynamic Workers](https://blog.cloudflare.com/dynamic-workers), [docs](https://developers.cloudflare.com/agents/tools/codemode/how-it-works/))

This is a significant data point for the language question: **a typed API surface plus a sandboxed scripting language may beat bespoke tool-calling protocols.** The "language for agents" may partly be a "language for agents to call tools in".

Other isolate-style options: Deno (permission flags), Wasm runtimes (Wasmtime, WasmEdge, Spin/Fermyon), and QuickJS-in-Wasm sandboxes.

---

## 4. MicroVMs and userspace kernels: full agent workspaces

When an agent needs a whole OS (package managers, compilers, Docker), the options are:

| | Firecracker (microVM) | gVisor (userspace kernel) |
|---|---|---|
| Isolation | Separate guest kernel via KVM | Re-implemented syscall layer in a process |
| Startup / overhead | <125 ms boot, <5 MiB/VM (published figures) | Near-native CPU, pays per syscall |
| Used by | AWS Lambda, Vercel Sandbox, E2B | Modal, Google Cloud Run/GKE Sandbox |
| macOS/Windows host | No native support | Linux only |

Neither one blocks outbound network or enforces business permissions by itself; those need policy on top. Docker built its own VMM for "Docker Sandboxes" so agents can run Docker-in-Docker safely. ([Fly.io comparison](https://fly.io/learn/firecracker-vs-gvisor/), [E2B](https://e2b.dev/), [Vercel](https://vercel.com/i/gvisor-vs-microvms), [Docker](https://www.docker.com/blog/why-microvms-the-architecture-behind-docker-sandboxes/), [security study, arXiv 2606.08433](https://arxiv.org/html/2606.08433))

**Portability gap:** the strongest isolation tech is Linux/KVM-only. On macOS, local agent sandboxes rely on Apple's Virtualization.framework, Seatbelt profiles, or containers in a Linux VM. A cross-platform, *local* agent sandbox with consistent semantics is still an open niche, and Wasm is the most promising way to fill it.

---

## 5. Hermetic and content-addressed code

### Unison: code as hashes

Each Unison definition is identified by a **hash of its syntax tree** and stored in an append-only database. Consequences ([docs](https://unison-lang.org/docs/the-big-idea), [LWN](https://lwn.net/SubscriberLink/978955/7316237b86da0179/)):

- **No dependency conflicts and no builds**: definitions are immutable, and renames are free.
- **Code can be shipped to where it runs**, with missing dependencies transferred on the fly. Deployment takes seconds on Unison Cloud.
- **Agent relevance:** a hallucinated name *can't* resolve to a malicious package, because references are hashes. Refactors by agents can't silently break callers. Caching test results per hash is trivial: if a definition's hash didn't change, its tests don't need to rerun.

Unison's downside for agents: tiny training-data footprint and a non-file-based workflow (code lives in a codebase manager). The *idea* of content-addressing is the portable lesson.

### Nix / Flox: hermetic environments

Nix devShells and flakes pin every tool, so an agent's environment is identical on a laptop, in CI, and in a sandbox. Flox markets this directly to agent workflows, and there's community tooling (e.g., `llm-agents.nix`, "padded cell" flakes meant to stop agents from inventing dependencies). ([Flox](https://github.com/flox/flox), [Codex+Nix guide](https://codex.danielvaughan.com/2026/05/30/codex-cli-nix-development-mcp-nixos-flakes-reproducible-agent-environments/)). Mostly vendor/blog sources.

---

## 6. Synthesis: a reference runtime stack

```
┌──────────────────────────────────────────────────────────────┐
│ Agent-written code (ideally a contract-bearing language)     │
├──────────────────────────────────────────────────────────────┤
│ Compiles to: Wasm component (WIT-typed, capability-scoped)   │
├──────────────────────────────────────────────────────────────┤
│ Host runtime: Wasmtime / browser / edge isolate              │
│   - deterministic mode: virtual clock, seeded RNG, recorded I/O
│   - capabilities injected: fs subtree, http allowlist, secrets
├──────────────────────────────────────────────────────────────┤
│ Optional outer boundary: microVM (Firecracker) or seL4 domain │
├──────────────────────────────────────────────────────────────┤
│ Any OS: Linux / macOS / Windows / bare metal                 │
└──────────────────────────────────────────────────────────────┘
Build inputs: content-addressed (Unison-style hashes or Nix store paths)
```

This stack answers "a runtime that supports many OS platforms" *without* a new OS: the portable layer is Wasm, and the OS is just a host. See [05](05-new-os-for-agents.md) for when that isn't enough.
