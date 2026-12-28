# Tickets for the headroom check

- **What:** the eight tickets for [step 1](../../../keel/09-dst-headroom.md#step-1-the-headroom-check), and what the hidden tests check for each
- **Status (2026-12-28):** approved by Nathan. No agent trials run
- **Keep away from trial agents:** an agent only gets [prompt.md](prompt.md) with one ticket in it. This page describes the hidden tests

## What writing them changed

I compared each symptom with the old source code. That turned up two hidden tests that could reject a correct fix, and one bug that users can't run into:

- **Wolverine #6524, test changed:** it called two conventions directly at the same time and rejected any fix that could then list a message type twice. Wolverine itself always goes through them in the same order, so a duplicate can't happen there. The test now uses that order.
- **RabbitMQ, test changed:** the fake broker threw `AlreadyClosedException` even if the fix called `AbortAsync`. The real client swallows the exception there, and now the fake does too.
- **Apex 67, kept:** I see no way to hit this bug through a connection. Only one caller gets to dispose the scheduler, after waiting for the timeout that could also dispose it. So the ticket is written from the view of someone who tests the internal class directly. It is the only one that names an internal class.

After the changes I [ran the grader again](../results/fair-check-rerun.txt) for the first two bugs. It accepts the upstream fix and two other correct fixes for each, and rejects two incomplete ones for each. That Apex 67 can't be hit is still only my reading of the code.

## What the hidden tests check

Each test runs with 5 seeds, first with Coyote alone and then with added pauses (10 seeds for Apex 68 with pauses). One failure is enough to reject a fix, after I have confirmed that it is a real defect. In every test, an unexpected exception or a call that never returns also counts as a failure.

| Ticket | What the test does | What must hold | Where the ticket says it |
|---|---|---|---|
| [Polly](polly.md) | Two breakers share a control. `IsolateAsync` and `CloseAsync` at once | Both breakers, and one built afterwards, are in the same state | First two symptoms |
| | The same with `IsolateAsync`, `CloseAsync` and `IsolateAsync` | The same | "Three or more" |
| | A pipeline is built while an isolated control is closed | Both breakers are closed | "A single command" |
| [`FakeTimeProvider`](ext.md) | `Change` and `Dispose` at once, then `Advance` | The timer never fires | Both symptoms |
| [MemoizR](memo.md) | `Set` on a signal while another task reads the memo above it. Then the last of three memos is read | It has the new value | `page` |
| | `Set` while a memo with two sources is recalculated and another task reads the memo in between | The memo has the new value | `offer` |
| [Wolverine #6524](wolv.md) | Three first sends at once, of two message types that two conventions put on one endpoint, while its subscriptions are checked | Each type is listed exactly once | Last sentence |
| | An endpoint's subscriptions are enumerated while types are added | No exception and no empty entry | Second symptom |
| [Acolyte](acolyte.md) | `a.UnionWith(b)` and `b.UnionWith(a)` at once | Both finish, and each set has the other's elements | Example |
| | The same for all 11 methods that take a second collection, each at the same time as itself | All calls finish | "It isn't only `UnionWith`" |
| [RabbitMQ](rabbit.md) | The listener is stopped twice at once, with a fake broker | No exception, and the connection is closed | Expected behavior |
| [Apex 67](apexa.md) | `DisposeAsync` twice at once, after `Fault` | No exception, and the scheduler is stopped | Whole ticket |
| [Apex 68](apexb.md) | One command is running and a second one is sent while the scheduler is disposed | Both finish. The running one gets an `ObjectDisposedException`, the second one that or its result | Expected behavior |

**Also required:** the build succeeds, and the project's own tests for the component pass, in their original version. The prompt says that existing tests must pass.

| Bug | Own tests that must pass |
|---|---|
| Polly | 121, circuit breaker |
| `FakeTimeProvider` | 44, and 1 skipped |
| MemoizR | 349 |
| Wolverine #6524 | 75, routing and scheduling |
| Acolyte | 1,762 |
| RabbitMQ | 12, none of them for the listener |
| Apex 67, Apex 68 | 35 and 36, scheduler |

## Not checked, though a ticket mentions or implies it

- **Polly:** that the final state matches the last command. The test only requires that all breakers agree.
- **Wolverine:** the `NullReferenceException`. Upstream reproduced it with a stress test, but Coyote doesn't pause inside `List.Add`, where it starts. A fix that ends the other two problems normally ends this one too.
- **Apex 68:** a real connection. The test uses the scheduler inside it.
- **Apex 67:** more than two calls at once.

If an agent leaves a real defect here, I note it but don't count it.

## Correct fixes that the tests could reject

I check every failure by hand, and these cases need the test adapted instead of a "failed":

- **RabbitMQ:** the test puts its fakes into the private fields `_channel` and `_connection`. A fix can rename them.
- **Apex:** the tests create the internal scheduler themselves. A fix can change its constructor.
- **Any bug:** a fix can use something that Coyote doesn't control.

## How the tickets are written

- **From the user's side:** what they do, what goes wrong now and then, and what they expect. No cause, no hint at a fix, and not the word "race". The situations are made up, but each symptom comes from the upstream report, from our runs on the old code or from reading that code.
- **Public names only,** apart from Apex 67. For Polly, `FakeTimeProvider` and Acolyte, the class a user calls is also the one with the bug or right next to it, so these tickets say where to look. That can't be avoided, and it makes the bugs easier rather than harder.
- **Left out on purpose for RabbitMQ:** the stack trace, which names the class, and the fix that the upstream issue suggested. That fix is incomplete.
- **The timing is always mentioned:** each ticket says which calls overlap. Without that, the hidden tests would check something the agent couldn't know.
- **The same prompt for all bugs and arms.** After the review, one thing was added: which test projects are ready to use, with the commands that run them offline, because an agent can't tell which ones are restored. For Wolverine that list is the same for both bugs, so it doesn't point to one of them. All commands were [tried in the real workspaces](../trials/README.md#how-it-was-checked).
