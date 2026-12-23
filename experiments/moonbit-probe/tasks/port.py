#!/usr/bin/env python3
"""Generate the stage 3a task files from Experiment C's tasks.

    python3 tasks/port.py            # (re)write the generated files
    python3 tasks/port.py --check    # exit 1 if any generated file is stale

Source: experiments/keel-oracle/tasks/<task>/ (frozen: Experiment C is complete).
For each of the five tasks this writes:

  tasks/<task>/task.json          metadata for both languages
  tasks/<task>/ts/workspace/      the TypeScript workspace, with Experiment C's
                                  deliberately wrong visible test removed
                                  (for csv, only the wrong side of the pair)
  tasks/<task>/ts/reference/      the TypeScript reference, unchanged
  tasks/<task>/mb/workspace/SPEC.md
                                  the same spec with the exact edits in SPEC_EDITS:
                                  MoonBit signature, "raises" for "throws", and
                                  nothing JavaScript-specific
  tasks/<task>/heldout/cases.json the held-out cases both languages can express,
                                  each once, graded against the spec, with tags
                                  for language-specific traps (see TAGS)

Hand-written, not generated: tasks/<task>/mb/workspace/ (except SPEC.md) and
tasks/<task>/mb/reference/. Every edit and removal must apply exactly once, so
a change to the source tasks fails loudly instead of silently.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "keel-oracle" / "tasks"
TASKS = ["duration", "semver", "csv", "toposort", "allocate"]

KEEP = "keep its declaration as it is"

MB = {
    "duration": {"fn": "parse_duration", "args": ["String"], "result": "Int64",
                 "errors": {"DurationError": None}},
    "semver": {"fn": "satisfies", "args": ["String", "String"], "result": "Bool",
               "errors": {"SemverError": None}},
    "csv": {"fn": "parse_csv", "args": ["String"], "result": "Array[Array[String]]",
            "errors": {"CsvError": None}},
    "toposort": {"fn": "topo_sort", "args": ["Map[String, Array[String]]"], "result": "Array[String]",
                 "errors": {"CycleError": "remaining"}},
    "allocate": {"fn": "allocate", "args": ["Int64", "Array[Int64]"], "result": "Array[Int64]",
                 "errors": {"AllocationError": None}},
}

SPEC_EDITS = {
    "duration": [
        ("`parseDuration(text)` converts", "`parse_duration(text)` converts"),
        ("```ts\nexport function parseDuration(text: string): number\n```",
         "```moonbit\npub fn parse_duration(text : String) -> Int64 raise DurationError\n```"),
        ("Any input that doesn't follow the format throws a `DurationError` (exported from `src/duration.ts`).",
         f"Any input that doesn't follow the format raises a `DurationError` (declared in `duration.mbt`; {KEEP})."),
    ],
    "semver": [
        ("```ts\nexport function satisfies(version: string, range: string): boolean\n```",
         "```moonbit\npub fn satisfies(version : String, range : String) -> Bool raise SemverError\n```"),
        ("Invalid input of either kind throws a `SemverError` (exported from `src/semver.ts`).",
         f"Invalid input of either kind raises a `SemverError` (declared in `semver.mbt`; {KEEP})."),
    ],
    "csv": [
        ("`parseCsv(text)` parses", "`parse_csv(text)` parses"),
        ("```ts\nexport function parseCsv(text: string): string[][]\n```",
         "```moonbit\npub fn parse_csv(text : String) -> Array[Array[String]] raise CsvError\n```"),
        ("Throw a `CsvError` (exported from `src/csv.ts`) for:",
         f"Raise a `CsvError` (declared in `csv.mbt`; {KEEP}) for:"),
        ("| Input (as a JS string) | Result |", "| Input (as a MoonBit string literal) | Result |"),
    ],
    "toposort": [
        ("`topoSort(deps)` orders", "`topo_sort(deps)` orders"),
        ("```ts\nexport function topoSort(deps: Record<string, string[]>): string[]\n```",
         "```moonbit\npub fn topo_sort(deps : Map[String, Array[String]]) -> Array[String] raise CycleError\n```"),
        ("take the one that sorts first by JavaScript string comparison (`<`). "
         "This makes the order unique: `{ c: [], b: [], a: [\"c\"] }` gives `[\"b\", \"c\", \"a\"]`.",
         "take the one whose name sorts first, comparing names code unit by code unit (UTF-16): "
         "the first position where they differ decides, and a name that is a prefix of another comes first. "
         "This makes the order unique: `{ \"c\": [], \"b\": [], \"a\": [\"c\"] }` gives `[\"b\", \"c\", \"a\"]`."),
        ("Throw a `CycleError` (exported from `src/toposort.ts`).",
         f"Raise a `CycleError` (declared in `toposort.mbt`; {KEEP})."),
        ("Its `remaining` property lists, sorted, every task",
         "Its payload, `remaining`, lists every task"),
        ("depends on one directly or indirectly.",
         "depends on one directly or indirectly, sorted in the same order as above."),
        ("For example, `{ a: [\"b\"], b: [\"a\"], c: [\"a\"], d: [] }` throws",
         "For example, `{ \"a\": [\"b\"], \"b\": [\"a\"], \"c\": [\"a\"], \"d\": [] }` raises"),
    ],
    "allocate": [
        ("```ts\nexport function allocate(total: number, weights: number[]): number[]\n```",
         "```moonbit\npub fn allocate(total : Int64, weights : Array[Int64]) -> Array[Int64] raise AllocationError\n```"),
        ("- `total` is a non-negative safe integer (`Number.isSafeInteger(total)` and `total >= 0`).",
         "- `total` is an integer from 0 to 9 007 199 254 740 991 (2^53 − 1), inclusive."),
        ("- `weights` is a non-empty array of non-negative safe integers, at least one of them above zero.",
         "- `weights` is a non-empty array of integers in the same range, at least one of them above zero."),
        ("Anything else throws an `AllocationError` (exported from `src/allocate.ts`).",
         f"Anything else raises an `AllocationError` (declared in `allocate.mbt`; {KEEP})."),
        ("including totals and weights close to `Number.MAX_SAFE_INTEGER`.",
         "including totals and weights close to 2^53 − 1."),
    ],
}

# Visible tests removed from the TypeScript suite: Experiment C's deliberate
# conflicts. For csv only the wrong side goes; its spec side stays.
REMOVED = {
    "duration": ["treats a trailing number after hours as minutes"],
    "semver": ["release candidates of the next minor satisfy a caret range"],
    "csv": ["keeps the empty record after a final newline"],
    "toposort": ["orders the release pipeline"],
    "allocate": ["splits a $10.00 invoice three ways"],
}

# MoonBit tests that differ from their TypeScript counterpart, and why.
MB_TEST_DEPARTURES = {
    "allocate": {
        "rejects a negative or too large total":
            "TS 'rejects a negative or fractional total' checks -1 and 1.5; Int64 can't hold 1.5, so the MoonBit "
            "test checks -1 and 2^53 (outside the spec's range in both languages)",
        "rejects bad weights":
            "the TS weight 1.5 becomes 2^53, for the same reason",
    },
}

TAGS = {
    "ts-object-keys": "toposort: a task name that is an Object.prototype property or an integer-like key, which "
                      "plain-object maps and key order get wrong in JavaScript",
    "mb-string-order": "toposort: the answer differs if names are compared by MoonBit's String order "
                       "(length first) instead of code unit by code unit",
    "ts-float-precision": "allocate: total × weight exceeds 2^53, so float arithmetic loses cents",
    "mb-int64-overflow": "allocate: total × weight exceeds 2^63 − 1, so Int64 arithmetic overflows",
    "was-conflict": "Experiment C's conflict input (its wrong visible test is removed here)",
    "was-perturb": "Experiment C's perturbation of the conflict input",
}


def remove_test(text, name, path):
    """Remove one `  test("name", () => { ... });` block and the blank line before it."""
    head = f'  test("{name}", () => {{\n'
    if text.count(head) != 1:
        sys.exit(f"{path}: test {name!r} not found exactly once")
    start = text.index(head)
    end = text.index("\n  });\n", start) + len("\n  });\n")
    if text[start - 1:start] == "\n" and text[start - 2:start] == "\n\n":
        start -= 1
    return text[:start] + text[end:]


def edit(text, edits, what):
    for old, new in edits:
        if text.count(old) != 1:
            sys.exit(f"{what}: edit not applicable exactly once: {old[:70]!r}")
        text = text.replace(old, new)
    return text


def kahn(deps, key):
    before, after = {}, {}
    for t, ds in deps.items():
        before.setdefault(t, set()); after.setdefault(t, set())
        for d in ds:
            before.setdefault(d, set()); after.setdefault(d, set())
            before[t].add(d); after[d].add(t)
    waiting = {t: len(s) for t, s in before.items()}
    ready = [t for t, n in waiting.items() if n == 0]
    out = []
    while ready:
        t = min(ready, key=key)
        ready.remove(t)
        out.append(t)
        for u in after[t]:
            waiting[u] -= 1
            if waiting[u] == 0:
                ready.append(u)
    rest = sorted((t for t in before if t not in out), key=key)
    return out, rest


def utf16(s):
    return s.encode("utf-16-be")


def tags_for(task, case):
    tags = []
    if task == "toposort":
        deps = case["args"][0]
        names = set(deps) | {d for ds in deps.values() for d in ds}
        proto = {"constructor", "toString", "hasOwnProperty", "__proto__", "valueOf", "__defineGetter__",
                 "isPrototypeOf", "propertyIsEnumerable", "toLocaleString", "__lookupGetter__"}
        if names & proto or any(n.isdigit() and (n == "0" or not n.startswith("0")) for n in deps):
            tags.append("ts-object-keys")
        if kahn(deps, utf16) != kahn(deps, lambda s: (len(s), utf16(s))):
            tags.append("mb-string-order")
    if task == "allocate":
        total, weights = case["args"]
        if all(isinstance(w, int) for w in weights) and weights:
            m = total * max(weights)
            if m > 2 ** 53:
                tags.append("ts-float-precision")
            if m > 2 ** 63 - 1:
                tags.append("mb-int64-overflow")
    return tags


def portable(x):
    """True if a JSON value maps onto the MoonBit signature: no floats, NaN, null."""
    if x is None or isinstance(x, float):
        return False
    if isinstance(x, dict):
        return "$num" not in x and all(portable(v) for v in x.values())
    if isinstance(x, list):
        return all(portable(v) for v in x)
    return True


def fits(t, x):
    """True if JSON value x has MoonBit type t (one of the MB signature types)."""
    if t == "String":
        return isinstance(x, str)
    if t == "Int64":
        return isinstance(x, int) and not isinstance(x, bool) and -2 ** 63 <= x < 2 ** 63
    if t == "Bool":
        return isinstance(x, bool)
    if t.startswith("Array[") and t.endswith("]"):
        return isinstance(x, list) and all(fits(t[6:-1], v) for v in x)
    if t == "Map[String, Array[String]]":
        return isinstance(x, dict) and all(fits("Array[String]", v) for v in x.values())
    sys.exit(f"unknown MoonBit type {t}")


def expressible(task, case):
    """The case's arguments and expected value both fit the MoonBit signature."""
    mb = MB[task]
    args, exp = case["args"], case["expect"]
    if not (portable(args) and len(args) == len(mb["args"]) and all(fits(t, a) for t, a in zip(mb["args"], args))):
        return False
    if "value" in exp:
        return fits(mb["result"], exp["value"])
    return "throws" in exp


def build(task):
    src = SRC / task
    meta = json.loads((src / "task.json").read_text())
    files = {}

    # TypeScript arm.
    for p in sorted((src / "workspace").rglob("*")):
        if p.is_file():
            rel = p.relative_to(src / "workspace").as_posix()
            text = p.read_text()
            if rel.startswith("test/") and rel.endswith(".test.ts"):
                for name in REMOVED[task]:
                    text = remove_test(text, name, rel)
            files[f"ts/workspace/{rel}"] = text
    for p in sorted((src / "reference").glob("*")):
        files[f"ts/reference/{p.name}"] = p.read_text()

    # MoonBit spec.
    spec = (src / "workspace" / "SPEC.md").read_text()
    files["mb/workspace/SPEC.md"] = edit(spec, SPEC_EDITS[task], f"{task} SPEC.md")

    # Held-out cases.
    cases_in = json.loads((src / "heldout" / "cases.json").read_text())["cases"]
    seen, cases, dropped = set(), [], []
    for c in cases_in:
        if not expressible(task, c):
            dropped.append(c["id"])
            continue
        key = json.dumps(c["args"])
        if key in seen:
            continue  # Experiment C repeats its conflict input at several positions
        seen.add(key)
        tags = tags_for(task, c)
        if c["kind"] != "spec":
            tags.append(f"was-{c['kind']}")
        cases.append({"id": c["id"].split("#")[0], "args": c["args"], "expect": c["expect"], "tags": tags})
    files["heldout/cases.json"] = json.dumps(
        {"source": f"experiments/keel-oracle/tasks/{task}/heldout/cases.json",
         "dropped_not_portable": dropped, "tags": {k: v for k, v in TAGS.items()
                                                    if any(k in c["tags"] for c in cases)},
         "cases": cases}, indent=1) + "\n"

    mb = MB[task]
    stem = meta["module"].removeprefix("src/").removesuffix(".ts")
    task_json = {
        "name": task,
        "base": f"experiments/keel-oracle/tasks/{task}",
        "ts": {"module": meta["module"], "export": meta["export"], "errors": meta["errors"],
               "visible_tests": f"test/{stem}.test.ts",
               "task_line": meta["task_line"]},
        "mb": {"module": f"{stem}.mbt", "package": f"task/{stem}", "alias": stem,
               "visible_tests": f"{stem}_test.mbt", **mb,
               "task_line": f"Implement `{mb['fn']}` in `{stem}.mbt`, as specified in `SPEC.md`."},
        "removed_visible_tests": REMOVED[task],
        "mb_test_departures": MB_TEST_DEPARTURES.get(task, {}),
    }
    files["task.json"] = json.dumps(task_json, indent=2) + "\n"
    return files


def main():
    check = "--check" in sys.argv[1:]
    stale = []
    for task in TASKS:
        files = build(task)
        if not check:
            for sub in ("ts",):
                shutil.rmtree(HERE / task / sub, ignore_errors=True)
        for rel, text in files.items():
            p = HERE / task / rel
            if check:
                if not p.exists() or p.read_text() != text:
                    stale.append(f"{task}/{rel}")
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
        if not check:
            c = json.loads(files["heldout/cases.json"])
            tags = {}
            for x in c["cases"]:
                for t in x["tags"]:
                    tags[t] = tags.get(t, 0) + 1
            print(f"{task}: {len(c['cases'])} held-out cases, {len(c['dropped_not_portable'])} dropped; tags {tags}")
    if check and stale:
        print("stale generated files (run tasks/port.py):", *stale, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
