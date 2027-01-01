# 12: Is a Simulation Toolkit Worth Building?

- **Question:** should Nathan build a deterministic simulation testing (DST) toolkit for an existing platform, as proposed in [08](08-dst-direction.md)?
- **Status (2027-01-01):** **decided: no toolkit, and no further work on DST in this repo.** The first two of four questions were enough to settle it. The trial of an existing tool suggested below isn't planned either
- **How:** reading only. No tool was run, and no agents were tried

---

## The short version

1. **Nobody here needs the part that's missing.** Two of Nathan's projects could use simulation. Neither depends on the crash behavior of files, which is the one clear gap in .NET.
2. **More exists than [08](08-dst-direction.md) assumed.** In .NET, scheduling, virtual time, replay, network faults and failed commits are all covered by some tool.
3. **The existing tools are young, not absent.** That is a reason to try one, not to write a competitor.
4. **Next, if anything:** simulate one real pipeline with an existing tool. That also gives the evidence we still lack, whether simulation finds real bugs that nobody planted.

## Question 1: who is it for?

I searched about 45 local repositories for concurrency and durable file writes, by keyword. Three have more than a handful of files with either: this repo and the two below.

### Instar: a weak fit

[Instar](https://github.com/nathanfox/instar) is a mutation testing tool for .NET. Its host runs many test processes at once, and has had timing trouble. I read the messages of eight commits that fix such problems:

| What went wrong | Fixes | Would a simulator find it? |
|---|---|---|
| A message and a closed connection arrived in an unexpected order | 1 (`8f927c6`) | **Yes,** with a fake test process |
| Real machines: blocked pool threads on Windows, memory running out, a dying process blamed on the next mutant | 3 | Hardly. The cause lies in the operating system |
| Tests that assumed a fast machine | 3, and 1 that only records a flaky test | Not a bug in the product. Virtual time would make such tests stable |

- **The cost:** the host has no seam for time or for processes, so both would have to be added first.
- **What does suit it:** small parts with no I/O, such as `RunSlots`, which shares slots and memory between runs. Coyote can test that today.

### A private .NET web service: a good fit, but not for a new toolkit

It collects events from clients over HTTP, stores them in Postgres, and sends alerts from an outbox. Retries, duplicates, crashes between two steps and several workers at once are its daily business.

- **It is ready for simulation.** Time is injected everywhere I looked: no direct reads of the system clock in `src/`. Storage is partly behind interfaces.
- **Much of the risk is already handled.** Duplicates are prevented by conditional writes inside database transactions, and tests run against a real Postgres.
- **The limit:** those guarantees live in SQL. A simulated store would check the service's logic, but not its queries or locks.
- **What it would need:** dropped, repeated and delayed requests, crashes before and after a commit, and virtual time. Causalia claims to offer all of these.
- **What it doesn't need:** torn writes or lost `fsync`. Postgres takes care of those.

## Question 2: what already exists?

### .NET

From project pages on 2027-01-01. Only Coyote and PawPrint have been run here ([09](09-dst-headroom.md#a-second-tool-pawprint)).

| | [Coyote](https://github.com/microsoft/coyote) | [PawPrint](https://github.com/WoofWare/WoofWare.PawPrint) | [Causalia](https://github.com/pjotrcasteel/Causalia) |
|---|---|---|---|
| **Scheduling** | Yes, by rewriting assemblies | Yes, by interpreting the program | Yes, for code that stays on its scheduler |
| **Replay** | Partly: 4 of 20 to 20 of 20 here | Yes | Yes, it says |
| **Virtual time** | Not checked | Yes | Yes |
| **Network faults** | None found | None found | Delay, drop, duplicate and partition for HTTP. Reordering too for messages |
| **Storage faults** | None found | Files in memory, no faults found | Failure before or after a commit, and restart with only committed data |
| **Lost `fsync`, torn writes** | No | None found | None found |
| **For agents** | Nothing found | Nothing found | A CLI with JSON output, replay tokens, and a guide for agents |
| **Maturity** | Microsoft, 1.6k stars, "as-is" without formal support | One author, calls itself unfinished. 14 stars | One owner, 1 star, 34 commits, about 1,000 downloads. .NET 10 only |

"None found" means not mentioned on the pages read, which for Causalia's long manual was partly through a summary.

**This corrects 08,** which listed network simulation as missing in .NET and had only noted Causalia's storage claim. Of the three things 08 wanted to add, one is left:

| 08 wanted | Now |
|---|---|
| Good network fault models | Causalia has one, at the level of requests and messages |
| One agent-friendly command: run seeds, replay, short trace | Causalia claims most of it. Untested |
| Good disk fault models | **Still missing in .NET** |

### The remaining gap: files that crash realistically

- **Without changing code,** [LazyFS](https://github.com/dsrhaslab/lazyfs) already loses unsynced data and tears writes for programs that use its mounted folder. That should include .NET, but its README doesn't say so. It needs Linux, and its faults are scripted rather than drawn from a seed.
- **In other languages,** [turmoil-fs](https://github.com/tokio-rs/turmoil/tree/main/crates/turmoil-fs) (Rust, marked unstable) and [detsim](https://pkg.go.dev/github.com/arshnah/detsim) (Go) simulate unsynced data that a crash loses.
- **In .NET, I found no library.** [Fencepost](https://github.com/Milindpatel/fencepost), a message broker in C#, wrote its own tests for this.
- **Who would want one:** people who write storage engines in .NET. I expect that to be a small group, and it doesn't include Nathan today.

### Other platforms

- **Rust and Go** are served by [madsim](https://github.com/madsim-rs/madsim), turmoil, [gosim](https://github.com/jellevandenhooff/gosim) and detsim.
- **Node** has small packages for replay and scheduling, and I found none that adds network and disk faults. One search only. Nathan's Node projects are mostly user interfaces.
- **Dart,** which Nathan uses a lot, wasn't searched. Those projects showed no sign of concurrency or durable files.

## Recommendation

**Decided on 2027-01-01:** the toolkit is dropped, as recommended here. The trial below stays an idea for whoever picks this up.

**Don't build a toolkit now.** The plan was to stop at the first clear "no", and the first question gives one: there is no user for the missing part. Questions 3 (does it find real bugs?) and 4 (what would it cost?) aren't worth answering for a toolkit.

**Instead, try simulation on the web service with Causalia,** as a small experiment:

1. **Model one path:** a client sends a batch, the server stores it, an alert goes out. Requests get lost, repeated and delayed, and either side can crash.
2. **Check a few rules:** no accepted event is lost, no change is recorded twice, and every alert is sent at least once.
3. **First prove that the setup works:** break the code on purpose, for example by removing the duplicate check, and see whether the simulation notices.
4. **Then run it on the real code.** Bugs, or a clean result over many seeds, are both useful.

**Three possible ends:**

| Result | What it means |
|---|---|
| It finds a real bug | Simulation pays off on real code, without a toolkit of our own |
| It finds nothing, but catches the deliberate breaks | Useful as a regression test. No case for more |
| Causalia gets in the way or is wrong | We know exactly what a better tool must do. **That would be the reason to reconsider a toolkit** |

**Risk:** Causalia has one owner and almost no users. It would be used only in tests, so replacing it later is cheap.

## What would change this

- Nathan starts something that writes its own durable files, such as a storage engine or a queue.
- He wants to build the disk part as an open-source project in its own right. That is a fair reason, but a different one from needing it.

## Decisions

| # | Decision | Outcome |
|---|---|---|
| 1 | **Build a toolkit?** | **Decided on 2027-01-01:** no |
| 2 | **Try Causalia on the web service instead?** | Recommended, but not planned. Work on DST ends here |
