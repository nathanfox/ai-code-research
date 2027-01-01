# 02: Verification and Correctness by Construction

- **Question:** Can languages that *prove* correctness make agent-written code trustworthy, and can agents actually use them today?
- **Short answer:** Yes, partially, and improving fast. The hard part is moving from *writing proofs* (which AI is getting good at) to *writing the right specifications* (which is still a human-judgment problem).

---

## 1. The verification spectrum

"Proving correctness" isn't binary. It's a ladder, and each rung costs more and guarantees more:

| Rung | Technique | Example tools | Guarantees | Agent-readiness |
|---|---|---|---|---|
| 0 | Example tests | pytest, Jest | Specific inputs work | Very high |
| 1 | Static types | TS, Rust, Go | No type errors; some invalid states unrepresentable | Very high |
| 2 | Property-based tests | Hypothesis, fast-check, proptest | Properties hold on many random inputs | High ([03](03-testing-as-agent-feedback-loop.md)) |
| 3 | Contracts + runtime checks | Eiffel, Ada/SPARK, `icontract`, Rust `debug_assert` | Pre/post-conditions checked when run | High |
| 4 | Refinement types | Liquid Haskell, F*, Flux (Rust) | Value-level constraints checked statically | Medium |
| 5 | Auto-active verification (SMT) | **Dafny**, **Verus**, Why3, Nagini, SPARK | Full functional correctness vs. spec; solver does most of the proof | Medium-high, rising |
| 6 | Interactive theorem proving | **Lean 4**, Rocq (Coq), Isabelle | Anything expressible in math; human/AI writes proof terms | Medium, rising very fast |
| 7 | Model checking of designs | **TLA+**, **Quint**, P, Alloy | Protocol/design-level safety and liveness | Medium |

Rungs 5 and 6 are what people usually mean by "languages that prove correctness".

---

## 2. Why this matters more with AI

Martin Kleppmann, ["Prediction: AI will make formal verification go mainstream" (Dec 2025)](https://martin.kleppmann.com/2025/12/08/ai-formal-verification.html):

1. Formal verification is about to get **much cheaper**, because LLMs can write proofs and proof checkers reject wrong ones, so hallucinations are harmless.
2. AI-generated code **needs** verification. Reviewing it by hand saves little time, but a machine-checked proof lets you trust code you haven't read.
3. The **precision** of formal methods offsets the **probabilistic** nature of LLMs.
4. The limit will soon be **culture, not technology**.

Skeptics ([HN thread](https://news.ycombinator.com/item?id=46294574)) note that most day-to-day bugs (confusing UIs, API drift) aren't spec-able, and that **real-world specs are hard to write**. Both points are fair and shape the research agenda below.

**The key asymmetry:** proof checking is *sound*. A proof assistant's kernel doesn't care whether a human, a model, or a random search wrote the proof. That makes formal verification the one feedback signal an agent **cannot reward-hack**, unless it changes the spec (see §6).

---

## 3. How well do agents do today?

### 3.1 Vericoding benchmark (Sept 2025)

"Vericoding" means generating verified code from a formal spec. ~12,500 specs: 3,029 Dafny, 2,334 Verus/Rust, 7,141 Lean. ([arXiv 2509.22908](https://arxiv.org/abs/2509.22908))

| Language | Off-the-shelf success rate |
|---|---|
| **Dafny** | **82%** |
| Verus (Rust) | 44% |
| Lean 4 | 27% |

- Adding natural-language descriptions **did not significantly help**. The formal spec carries the information.
- Verus's ghost-vs-exec type split was a notable source of failure.

**AlgoVeri** (Feb 2026; 77 classical algorithms in all three languages): *"while Dafny allows models to focus on logical correctness, Verus and Lean trap models in persistent syntactic and semantic barriers."* ([arXiv 2602.09464](https://arxiv.org/html/2602.09464v1))

Other benchmarks: [Verina](https://arxiv.org/html/2505.23135v2) (Lean; proof generation is the bottleneck), [VerifyThisBench](https://arxiv.org/html/2505.19271v2) (code + spec + proof from natural language, all at once).

### 3.2 Agentic proof systems

- **AutoVerus** (MSR, OOPSLA): a multi-agent pipeline mimicking expert phases (draft → refine → debug) proved >90% of 150 Verus tasks with GPT-4o. ([arXiv 2409.13082](https://arxiv.org/abs/2409.13082))
- **VeruSAGE-Bench**: 849 proof tasks from 8 real Verus-verified Rust systems. The best agent/model combo completed >80%. ([MSR](https://www.microsoft.com/en-us/research/publication/verusage-a-study-of-agent-based-verification-for-rust-systems/))
- **Harmonic's Aristotle** reached a gold-medal equivalent at IMO 2025, solving five of six problems with formal solutions. Geometry used a separate solver outside Lean. **Math, Inc.'s Gauss** autoformalized the 24-dimensional sphere-packing proof in about two weeks (reported size varies: about 120,000 lines in Scientific American, over 200,000 in IEEE Spectrum). ([Aristotle report](https://arxiv.org/html/2510.01346v1), [IEEE Spectrum](https://spectrum.ieee.org/amp/ai-proof-verification-2675516673), [Scientific American](https://www.scientificamerican.com/article/what-happens-when-ai-starts-checking-mathematicians-work))
- **Rust → Lean pipeline** (Runtime Verification, May 2026): production Rust crypto code translated to Lean, proved with Aristotle and Aleph as AI provers, and checked by the Lean kernel, *"so AI output cannot compromise soundness."* ([arXiv 2605.30106](https://arxiv.org/html/2605.30106))

### 3.3 Industrial precedent (pre-LLM, now LLM-adjacent)

- **AWS Cedar** (authorization language): Lean models about 10× smaller than the Rust production code, plus **differential random testing** checking that Lean and Rust agree on millions of inputs. ([Lean use case](https://lean-lang.org/use-cases/cedar/), [AWS blog](https://aws.amazon.com/blogs/opensource/lean-into-verified-software-development))
- AWS also uses **Dafny** for its policy-authorization engine and crypto libraries.
- **Dafny as an opaque intermediate language**: an Amazon-coauthored prototype has Claude generate Dafny, verifies it, then compiles to Python. The user never sees Dafny. ([arXiv 2501.06283](https://arxiv.org/abs/2501.06283))

That last pattern deserves attention: **the verification-aware language doesn't need to be the language humans read.** It can be an internal representation the agent works in.

### 3.4 Design-level verification (TLA+/Quint)

- **Valid TLA+ isn't correct TLA+.** On TLA+-Bench, 69% of the specifications passed the model checker in the best of eight settings, but only 41% also behaved like the reference. ([arXiv 2607.23425](https://arxiv.org/abs/2607.23425)) Another study of 30 LLMs measured 8.6% semantic correctness. ([arXiv 2606.05792](https://arxiv.org/abs/2606.05792)) SysMoBench found that models handle small systems such as a spinlock well, but show "limited ability in comprehending and abstracting large, complex systems such as a Raft implementation". ([arXiv 2509.23130](https://arxiv.org/abs/2509.23130))
- **Specular** builds TLA+ models of real systems and checks them against **execution traces from the real code**. For every bug it finds, it produces a test that replays the bug there. ([arXiv 2607.25333](https://arxiv.org/abs/2607.25333))
- A Quint pipeline for CosmWasm contracts *mechanically* transpiles code into Quint stubs and lets the LLM fill them in. The authors credit that split between mechanical and statistical synthesis for their results. ([arXiv 2501.12972](https://arxiv.org/html/2501.12972v1))

Most of these are 2026 preprints. Treat the numbers as directional.

---

## 4. Why Dafny does best: lessons for language design

Dafny's lead isn't an accident. It suggests concrete design principles:

1. **Specs live next to code, in the same syntax** (`requires`, `ensures`, `invariant`, `decreases`). No separate proof language to learn.
2. **The SMT solver discharges most obligations.** The model supplies *hints* (loop invariants, lemmas), not full proof terms. That suits LLMs: the work looks like "write a plausible assertion", not "construct a precise term".
3. **Errors are localized.** "This postcondition might not hold on this return path" is actionable feedback.
4. **Imperative/functional familiarity.** It reads like C#/TS, so it's close to training data.
5. **Compiles to mainstream targets** (C#, Java, JS, Go, Python), so verified code *ships*.

Where Verus and Lean struggle:

- **Verus:** two-world typing (ghost vs. exec), Rust borrow-checker interactions, and less training data.
- **Lean:** a very large surface (tactics, Mathlib naming), proof-term precision, and fast-moving libraries. Lean's upside is that it's where the strongest AI provers are being trained, so it may overtake Dafny for hard proofs.

**Weakness of SMT-based approaches:** solver instability ("brittleness"). A tiny change can make a proof time out. For agents this looks like a flaky test. Making verification *predictable* is an open design problem.

---

## 5. The real bottleneck: specifications

The vericoding benchmarks *give* the model a formal spec. In real work someone has to write it, and:

- A spec that is **too weak** lets wrong code verify (e.g., `ensures true`).
- A spec that is **wrong** gives a correct proof of the wrong thing.
- Agents asked to write both spec and code can **collude with themselves**.

Ideas for closing the gap:

| Approach | Description |
|---|---|
| **Spec ladder** | Start with example tests → generalize to properties ([03](03-testing-as-agent-feedback-loop.md)) → promote properties to contracts → promote contracts to proofs. Each step is checkable. |
| **Differential specs** | A small reference model (like Cedar's Lean model) plus differential testing against the fast implementation. The spec is *executable*. |
| **Spec mutation** | Mutate the spec. If the code still verifies, the spec is under-constrained. Mutation testing for specifications. |
| **Spec review by humans, code by agents** | Specs are typically far shorter than code (Cedar's are ~10× smaller), so human attention goes where it counts. |
| **Spec/code separation of duties** | One agent writes the spec from requirements, another writes code against it, and neither can edit the other's artifact. |
| **Trace conformance** | Like Specular: check that the spec accepts real execution traces. |

---

## 6. Takeaways for an agent-native language

1. **Contracts should be first-class syntax**, Dafny-style, and **executable** (runtime-checked in tests) as well as **provable** (statically discharged when possible).
2. **Make verification gradual.** Unverified → runtime-checked → SMT-verified → kernel-checked, per function, with the toolchain reporting the level each function has reached.
3. **The spec is the protected artifact.** The toolchain should track spec changes separately and require elevated review when they happen.
4. **Consider "verified IR" architectures.** Agents generate a verification-aware IR (Dafny-like), and humans read and ship mainstream code compiled from it.
5. **Prefer SMT-backed auto-active verification for everyday code** and reserve Lean-style interactive proofs for deep invariants.
