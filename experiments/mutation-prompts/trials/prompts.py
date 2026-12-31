#!/usr/bin/env python3
"""The prompts of both arms. Usage: prompts.py <library> <general|mutants>   prints the first two rounds, with made-up results"""
import json
import sys

from shared import DATA, LIBS, functions, order

PER_ROUND = 10
FIRST = """This folder holds the TypeScript library {library}.

{task}

{frame}"""
FRAME = """The functions:
{functions}

Rules:
- Cover all of the listed functions before you go deeper into any one of them.
- Only tests in `{tests}` count. Don't change the library. If you change its code to try something, change it back.
- Your tests must pass on the library as it is now. Tests that read the source code as text don't count.
- If you find a bug in the library, don't fix it. Add a test that shows it, and so fails now, to `{bugs}`. There, the library is imported from '{entry}'.
- Work in rounds: you will be asked to continue. You may be stopped at any moment, so finish one test before you start the next.

Running tests:
- One file: `{one}`
- All: `{every}`{note}
"""
GENERAL = "Improve the tests of the functions listed below, so that they catch bugs that today's tests miss."
GENERAL_NEXT = "Keep going. What isn't tested well yet in the listed functions?"
MUTANTS = """Improve the library's tests, so that they catch bugs that today's tests miss. Below are changes to the functions listed here that none of today's tests notice. For each change, write a test that passes now and would fail with the change. If a change makes no difference to how the library behaves, add a line with its number and the reason to `{equivalent}` instead.

{changes}"""


def equivalent(lib):
    return LIBS[lib]["tests"] + "equivalent.txt"


def change(n, m, source):
    """one mutant as a small diff of whole lines"""
    rows = source.split("\n")
    a, b = m["start"]["line"] - 1, m["end"]["line"] - 1
    new = (rows[a][:m["start"]["column"] - 1] + m["new"] + rows[b][m["end"]["column"] - 1:]).split("\n")
    old = rows[a:b + 1]
    if len(old) > 12:
        old = old[:8] + [f"... {len(old) - 10} more lines ..."] + old[-2:]
    return f"{n}. `{m['file']}`, line {a + 1}, in `{m['unit'][1]}`\n```diff\n" + "\n".join([f"-{x}" for x in old] + [f"+{x}" for x in new]) + "\n```"


class Mutants:
    """Which mutants to show: up to 10 a round, those that survived the last round once more, then new ones."""

    def __init__(self, lib, repeat):
        self.scope = json.loads((DATA / f"{lib}.scope.json").read_text())
        self.source = json.loads((DATA / f"{lib}.source.json").read_text())
        self.queue, self.number, self.shown, self.times, self.now = order(self.scope, repeat), {}, [], {}, []

    def next(self, again=()):
        again = [m for m in again if self.times[m["id"]] < 2]
        self.now = again + [self.queue.pop(0) for _ in range(min(PER_ROUND - len(again), len(self.queue)))]
        for m in self.now:
            self.number.setdefault(m["id"], len(self.number) + 1)
            self.times[m["id"]] = self.times.get(m["id"], 0) + 1
            if m["id"] not in self.shown:
                self.shown.append(m["id"])
        return self.now

    def text(self, ms):
        return "\n\n".join(change(self.number[m["id"]], m, self.source[m["file"]]) for m in ms)


def frame(lib, repeat):
    """the function list and the rules, the same in both arms"""
    t = LIBS[lib]
    scope = json.loads((DATA / f"{lib}.scope.json").read_text())
    names = "\n".join(f"- `{u['name']}` in `{u['file']}`, lines {u['start']}-{u['end']}" for u in functions(scope, repeat))
    return FRAME.format(functions=names, **{k: t[k] for k in ("tests", "bugs", "entry", "one", "every", "note")})


def first(lib, arm, repeat, mutants=None):
    task = GENERAL if arm == "general" else MUTANTS.format(equivalent=equivalent(lib), changes=mutants.text(mutants.next()))
    return FIRST.format(library=lib, task=task, frame=frame(lib, repeat))


def later(lib, arm, mutants=None, dead=(), claimed=()):
    """dead: ids that the tests now catch. claimed: numbers that the agent calls equivalent."""
    if arm == "general":
        return GENERAL_NEXT
    left = [m for m in mutants.now if m["id"] not in dead and mutants.number[m["id"]] not in claimed]
    caught = [str(mutants.number[m["id"]]) for m in mutants.now if m["id"] in dead]
    before = set(mutants.shown)
    now = mutants.next(left)
    old, new = [m for m in now if m["id"] in before], [m for m in now if m["id"] not in before]
    if not now:
        return GENERAL_NEXT  # nothing left to show, but the money has to be spent like in the other arm
    parts = [f"Your tests now catch {'change ' + caught[0] if len(caught) == 1 else 'changes ' + ', '.join(caught)}." if caught else "Your tests catch none of these changes yet."]
    if old:
        parts.append("Not caught yet:\n\n" + mutants.text(old))
    if new:
        parts.append(f"More changes that no test notices. Do the same for {'it' if len(new) == 1 else 'them'}:\n\n" + mutants.text(new))
    return "\n\n".join(parts)


if __name__ == "__main__":
    lib, arm = sys.argv[1:]
    m = Mutants(lib, 1) if arm == "mutants" else None
    print(first(lib, arm, 1, m) + "\n\n=== round 2 ===\n\n" + later(lib, arm, m, [x["id"] for x in m.now[:7]] if m else (), [m.number[m.now[7]["id"]]] if m else ()))
