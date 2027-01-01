# 05: Do We Need a New Operating System?

- **Question:** Does the agent era need a new OS, either to run agent-written software everywhere or to safely host the agents themselves?
- **Short answer:** Probably **not a new general-purpose OS**. What's needed is a **new security and resource boundary**: capability-based, verifiable, and agent-aware. It can sit on top of existing OSes (Wasm, sandbox layers) or *underneath* them (seL4-style microkernels) for high-assurance cases.

---

## 1. Two different questions hiding here

| Question | What "OS" means | Likely answer |
|---|---|---|
| **A. An OS to run software that agents write** | Portability layer for generated programs | Wasm/WASI already plays this role ([04](04-runtime-hosting-portability.md)) |
| **B. An OS to host agents themselves** | Scheduling LLM calls, memory/context, tool access, isolation between agents | Active research area: AIOS, AgenticOS, seL4 agent sandboxes |

---

## 2. Research landscape

### AIOS: the LLM as an OS-managed resource

**AIOS: LLM Agent Operating System** (Rutgers; arXiv 2403.16971, v5 Aug 2025). Treats LLM inference, context memory, storage, and tools as kernel-managed resources with scheduling, so agents don't monopolize the model. Reports up to **2.1× faster** execution serving agents from various frameworks. ([arXiv](https://arxiv.org/abs/2403.16971), [code](https://github.com/agiresearch/AIOS))

Critique: this is "OS" in the *resource-manager* sense (closer to a middleware runtime) and doesn't replace Linux.

### seL4-based agent confinement

- **"Taming AI Agents with seL4"** (preprint, Nov 2026): each agent and tool runs in its own seL4 Microkit protection domain, and every tool call or agent handoff goes through a **capability**. Reports prompt-injection success dropping from **48% to 7%** while task completion is preserved. A single, recent preprint, so not yet independently validated. ([arXiv 2611.38113](https://arxiv.org/pdf/2611.38113))
- **Agentic-seL4** (University of Surrey + Sheffield + Melbourne, funded by ARIA's Safeguarded AI programme): building a "rigorously verified sandbox that controls what AI agents can access and do". ([EurekAlert](https://www.eurekalert.org/news-releases/1147889))

seL4 matters because it's a **formally verified** kernel: proofs cover functional correctness and isolation. That's the same "trust the proof, not the code" argument from [02](02-verification-and-provable-correctness.md), applied to the OS.

### AgenticOS and capability models

**AgenticOS** (arXiv 2606.21129) argues the security boundary should move down into the **OS capability model** instead of relying on prompt filtering, tool allowlists, or app-layer checks. ([PDF](https://arxiv.org/pdf/2606.21129))

Adjacent work:

- **CaMeL**: a capability layer that separates trusted control flow from untrusted data in LLM agents ([paper](https://arxiv.org/abs/2503.18813), [a critique and extension](https://arxiv.org/html/2505.22852v1)).
- **AgentBound**: execution boundaries for agents ([arXiv 2510.21236](https://arxiv.org/pdf/2510.21236)).
- **Sandlock**: a Linux sandbox on Landlock + seccomp.
- **LACUNA**: agents as "recursive program holes" ([arXiv 2605.28617](https://arxiv.org/pdf/2605.28617)).

---

## 3. Why not a new general-purpose OS?

1. **Drivers and hardware support** are the moat. Every new OS dies on this (see Fuchsia's narrow deployment and Redox's slow progress).
2. **Agents need existing tools.** Compilers, package managers, browsers, and databases all assume POSIX/Win32.
3. **The useful properties are layerable.** Capability confinement (Wasm, CHERI hardware, Landlock), determinism (Wasm, DST hypervisors), and verified isolation (seL4 as a hypervisor *under* Linux VMs) can all be added without replacing the OS.
4. **Training data.** Agents know Linux extremely well. A new OS is the ultimate low-resource "language".

## 4. Where a new OS-like layer *does* make sense

| Niche | Rationale |
|---|---|
| **High-assurance agent hosts** (defense, finance, critical infrastructure) | seL4-style verified isolation between agents, tools, and data is worth the cost |
| **Agent-native "process model"** | Today an "agent" is a pile of processes plus API calls. An OS abstraction for *agent* (identity, budget, capabilities, audit log, context memory) could standardize what every framework reinvents |
| **Unikernels for generated services** | A generated microservice compiled with a minimal kernel (MirageOS-style) has a tiny attack surface and fast boot. Wasm is eating much of this niche |
| **Deterministic machines** | An OS/hypervisor where all nondeterminism is recorded (like Antithesis), for agent debugging and simulation |

---

## 5. A sketch: the "agent process" abstraction

If you *were* to design OS-level primitives for agents, they might be:

```
agent {
  identity:      signed principal (who launched it, on whose behalf)
  budget:        tokens, CPU, wall-clock, $ (kernel-enforced, like rlimits)
  capabilities:  unforgeable handles: fs subtree, net allowlist, tool endpoints, secrets
  taint:         data-flow labels (CaMeL-style): untrusted input can't drive privileged calls
  journal:       append-only log of every effect, for replay and audit
  context:       managed memory (AIOS-style), swappable and inspectable
  children:      spawn with ≤ parent capabilities (attenuation)
}
```

Every item exists *somewhere* (rlimits, capabilities, IFC labels, journaling filesystems), but nothing combines them for agents. That could be a userland runtime first (on Wasmtime or a microVM) and only later move into a kernel.

---

## 6. Takeaway

- For **portability**, Wasm is the "new OS" in practice.
- For **safety**, the frontier is **capabilities plus information-flow control plus verified isolation**, and the research (seL4 agent sandboxes, AgenticOS, CaMeL) is about months old.
- A good research contribution here would be a **userland "agent process" runtime** with the primitives above, built on Wasm components, with an optional seL4 backend for high assurance.
