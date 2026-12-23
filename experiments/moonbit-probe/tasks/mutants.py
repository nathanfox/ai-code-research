#!/usr/bin/env python3
"""Mutants of the reference solutions, in both languages, and the fix variants built from them.

    python3 tasks/mutants.py            # validate every mutant, then (re)write tasks/<task>-fix/
    python3 tasks/mutants.py --check    # validate only; exit 1 on any failure

Two kinds, each a list of exact edits to the reference (every edit must apply
exactly once), with the same mistake made in both languages:

  planted  Experiment C's planted bugs (keel-oracle/tasks/make_fix_tasks.py,
           imported for TypeScript, ported here for MoonBit). Applied all
           together they make the fix variant, tasks/<task>-fix/. Each one alone
           must fail at least one visible test.
  subtle   Mistakes the visible tests miss. Each one alone must pass every
           visible test and fail at least one held-out case. They measure test
           strength: how many of them the agent's own tests catch (evaluate.py).
           A mistake with a different footprint per language is left out: naive
           float code for allocate passes every held-out case in TypeScript,
           while the Int64 version fails two, so it can't be compared.

The validation runs every mutant through the real graders (scripts/grading.py)
and also reports, per mutant id, which held-out cases each language's version
fails, so the two versions can be compared.
"""
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import grading  # noqa: E402

spec = importlib.util.spec_from_file_location("kofix", HERE.parent.parent / "keel-oracle" / "tasks" / "make_fix_tasks.py")
kofix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kofix)

TASKS = ["duration", "semver", "csv", "toposort", "allocate"]

# MoonBit versions of Experiment C's planted bugs, in the same order as kofix.BUGS.
MB_PLANTED = {
    "duration": [
        [("    // Longest unit first: \"ms\" before \"m\".\n"
          "    let unit = if i + 1 < n && text[i] == 109 && text[i + 1] == 115 {\n      4\n    } else if i < n && text[i] == 100 {",
          "    let unit = if i < n && text[i] == 100 {"),
         ("    } else if i < n && text[i] == 115 {\n      3\n    } else {",
          "    } else if i < n && text[i] == 115 {\n      3\n    } else if i + 1 < n && text[i] == 109 && text[i + 1] == 115 {\n"
          "      4\n    } else {")],
        [("    next = unit + 1", "    next = unit")],
        [("  // Round half up: floor(num / den + 1/2).\n  ((num * 2N + den) / (den * 2N)).to_int64()",
          "  (num / den).to_int64()")],
        [('  ("d", 86_400_000L),', '  ("d", 8_640_000L),')],
    ],
    "semver": [
        [("  if an && bn {\n    // No leading zeros, so a longer numeral is larger.\n"
          "    if a.length() != b.length() {\n      cmp_int(a.length().to_int64(), b.length().to_int64())\n"
          "    } else {\n      cmp_ascii(a, b)\n    }\n  } else if an {",
          "  if an && bn {\n    cmp_ascii(a, b)\n  } else if an {")],
        [("      release(0L, v.minor + 1L, 0L)", "      release(1L, 0L, 0L)")],
        [("      release(v.major, v.minor + 1L, 0L)", "      release(v.major + 1L, 0L, 0L)")],
        [("    if !set.iter().all(c => test_one(c, v)) {", "    if !set.iter().any(c => test_one(c, v)) {")],
    ],
    "csv": [
        [("    j < n && (text[j] == lf || (text[j] == cr && j + 1 < n && text[j + 1] == lf))",
          "    j < n && text[j] == lf")],
        [("            field = field + text[start:i + 1].to_owned()\n            i += 2",
          "            field = field + text[start:i + 1].to_owned()\n            i += 1")],
        [("    if text[i] == comma {\n      i += 1\n      continue\n    }",
          "    if text[i] == comma {\n      i += 1\n      if i >= n {\n        records.push(record)\n        return records\n      }\n"
          "      continue\n    }")],
        [("    records.push(record)\n    record = []",
          "    if !(record.length() == 1 && record[0] == \"\") {\n      records.push(record)\n    }\n    record = []")],
    ],
    "toposort": [
        [("    let mut best = 0\n    for i in 1..<ready.length() {\n      if lex(ready[i], ready[best]) < 0 {\n"
          "        best = i\n      }\n    }\n    let t = ready.remove(best)",
          "    let t = ready.remove(0)")],
        [("    for d in ds {\n      node(d)", "    for d in ds {\n      if !deps.contains(d) {\n        continue\n      }\n      node(d)")],
        [("    waiting[t] = s.length()", "    ignore(s)\n    waiting[t] = deps.get(t).map(ds => ds.length()).unwrap_or(0)")],
    ],
    "allocate": [
        [("  order.sort_by((a, b) => if rems[a] == rems[b] {\n    a - b\n  }",
          "  order.sort_by((a, b) => if rems[a] == rems[b] {\n    b - a\n  }")],
        # TS: "fractional numbers pass validation". Int64 has no fractions; the
        # MoonBit version lets values above 2^53 - 1 through instead.
        [("  x >= 0L && x <= MAX_SAFE", "  x >= 0L")],
        [("  if sum == 0N {\n    raise AllocationError(\"at least one weight must be above zero\")\n  }\n", "")],
    ],
}

SUBTLE = {
    "duration": [
        {"id": "trailing-dot", "desc": "a number may end in '.' (\"1.s\")",
         "ts": [("const COMPONENT = /^(\\d+(?:\\.\\d+)?)(ms|d|h|m|s)/;", "const COMPONENT = /^(\\d+(?:\\.\\d*)?)(ms|d|h|m|s)/;")],
         "mb": [("      if i == fstart {\n        raise DurationError(\"expected digits after '.' in \\{text}\")\n      }\n", "")]},
        {"id": "no-skipped-units", "desc": "after the first component, units can't be skipped (\"1h1s\" is rejected)",
         "ts": [("    if (unit < next) throw", "    if (unit < next || (rest !== text && unit !== next)) throw")],
         "mb": [("    if unit < next {", "    if unit < next || (start > 0 && unit != next) {")]},
        {"id": "trims-whitespace", "desc": "leading and trailing whitespace is ignored",
         "ts": [("  let rest = text;", "  let rest = text.trim();")],
         "mb": [("pub fn parse_duration(text : String) -> Int64 raise DurationError {\n  let n = text.length()",
                 "pub fn parse_duration(text : String) -> Int64 raise DurationError {\n"
                 "  let text = text.trim(chars=\" \\t\\n\\r\").to_owned()\n  let n = text.length()")]},
    ],
    "semver": [
        {"id": "numeric-above-alpha", "desc": "a numeric prerelease identifier ranks above an alphanumeric one",
         "ts": [("  if (an) return -1;\n  if (bn) return 1;", "  if (an) return 1;\n  if (bn) return -1;")],
         "mb": [("  } else if an {\n    -1\n  } else if bn {\n    1\n  }", "  } else if an {\n    1\n  } else if bn {\n    -1\n  }")]},
        {"id": "prerelease-leading-zero", "desc": "numeric prerelease identifiers may have leading zeros",
         "ts": [('    if (/^\\d+$/.test(id) && id.length > 1 && id[0] === "0") {', "    if (false) {")],
         "mb": [("      if all_digits(id) && id.length() > 1 && id[0] == 48 {",
                 "      if all_digits(id) && id.length() > 1 && id[0] == 48 && false {")]},
        {"id": "v-prefix", "desc": "a leading 'v' on a version is accepted",
         "ts": [('  const m = typeof text === "string" ? VERSION.exec(text) : null;',
                 '  const m = typeof text === "string" ? VERSION.exec(text.replace(/^v/, "")) : null;')],
         "mb": [("fn parse_version(text : String) -> Version raise SemverError {\n  let mut core = text",
                 "fn parse_version(text : String) -> Version raise SemverError {\n"
                 "  let text = if text.has_prefix(\"v\") { text[1:].to_owned() } else { text }\n  let mut core = text")]},
        {"id": "blank-range-matches", "desc": "an empty or all-space range matches every version",
         "ts": [("  const sets = parseRange(range);", '  if (range.trim() === "") return true;\n  const sets = parseRange(range);')],
         "mb": [("  let sets = parse_range(range)",
                 "  if range.trim(chars=\" \").length() == 0 {\n    return true\n  }\n  let sets = parse_range(range)")]},
    ],
    "csv": [
        {"id": "cr-after-quote", "desc": "a lone CR may follow a closing quote",
         "ts": [("    if (i < n && text[i] !== \",\" && !atTerminator(i)) throw",
                 "    if (i < n && text[i] !== \",\" && !atTerminator(i) && text[i] !== \"\\r\") throw")],
         "mb": [("      if i < n && text[i] != comma && !at_terminator(i) {",
                 "      if i < n && text[i] != comma && !at_terminator(i) && text[i] != cr {")]},
        {"id": "collapse-empty-lines", "desc": "consecutive empty lines count as one empty record",
         "ts": [("    records.push(record);\n    record = [];",
                 "    const blank = record.length === 1 && record[0] === \"\";\n"
                 "    const prev = records[records.length - 1];\n"
                 "    if (!(blank && prev && prev.length === 1 && prev[0] === \"\")) records.push(record);\n    record = [];")],
         "mb": [("    records.push(record)\n    record = []",
                 "    let blank = record.length() == 1 && record[0] == \"\"\n"
                 "    let prev_blank = records.length() > 0 &&\n      records[records.length() - 1].length() == 1 &&\n"
                 "      records[records.length() - 1][0] == \"\"\n"
                 "    if !(blank && prev_blank) {\n      records.push(record)\n    }\n    record = []")]},
        {"id": "strip-final-cr", "desc": "a CR at the very end of the input is dropped",
         "ts": [("    record.push(field);\n    if (i >= n) { records.push(record); return records; }",
                 "    if (i >= n && field.endsWith(\"\\r\")) field = field.slice(0, -1);\n"
                 "    record.push(field);\n    if (i >= n) { records.push(record); return records; }")],
         "mb": [("    record.push(field)\n    if i >= n {\n      records.push(record)\n      return records\n    }",
                 "    if i >= n && field.has_suffix(\"\\r\") {\n      field = field[:field.length() - 1].to_owned()\n    }\n"
                 "    record.push(field)\n    if i >= n {\n      records.push(record)\n      return records\n    }")]},
    ],
    "toposort": [
        {"id": "remaining-unsorted", "desc": "a CycleError's remaining tasks are in insertion order, not sorted",
         "ts": [("filter((t) => !placed.has(t)).sort());", "filter((t) => !placed.has(t)));")],
         "mb": [("    remaining.sort_by(lex)\n", "")]},
        {"id": "fifo-after-start", "desc": "only the initially ready tasks are sorted; later ones go first come, first served",
         "ts": [("    // Few tasks: a linear scan for the smallest is simpler than a heap.\n"
                 "    let best = 0;\n    for (let i = 1; i < ready.length; i++) if (ready[i] < ready[best]) best = i;\n"
                 "    const t = ready.splice(best, 1)[0];", "    const t = ready.shift()!;"),
                ("  const ready = [...waiting].filter(([, n]) => n === 0).map(([t]) => t);",
                 "  const ready = [...waiting].filter(([, n]) => n === 0).map(([t]) => t).sort();")],
         "mb": [("    let mut best = 0\n    for i in 1..<ready.length() {\n      if lex(ready[i], ready[best]) < 0 {\n"
                 "        best = i\n      }\n    }\n    let t = ready.remove(best)", "    let t = ready.remove(0)"),
                ("  let out = []\n  while ready.length() > 0 {", "  ready.sort_by(lex)\n  let out = []\n  while ready.length() > 0 {")]},
    ],
    "allocate": [
        {"id": "leftover-to-one", "desc": "all leftover cents go to the single largest remainder",
         "ts": [("  for (const i of order) {\n    if (left === 0n) break;\n    parts[i] += 1n;\n    left -= 1n;\n  }",
                 "  parts[order[0]] += left;")],
         "mb": [("  for i in order {\n    if left == 0N {\n      break\n    }\n    parts[i] = parts[i] + 1N\n    left = left - 1N\n  }",
                 "  parts[order[0]] = parts[order[0]] + left")]},
        {"id": "ties-by-weight", "desc": "equal remainders go to the larger weight first, then the lower index",
         "ts": [("rems[a] === rems[b] ? a - b :", "rems[a] === rems[b] ? (w[a] === w[b] ? a - b : w[a] > w[b] ? -1 : 1) :")],
         "mb": [("  order.sort_by((a, b) => if rems[a] == rems[b] {\n    a - b\n  }",
                 "  order.sort_by((a, b) => if rems[a] == rems[b] {\n    if w[a] == w[b] {\n      a - b\n"
                 "    } else if w[a] > w[b] {\n      -1\n    } else {\n      1\n    }\n  }")]},
    ],
}

MB_FIX_LINE = "`moon test` is failing. Fix the bugs in `{module}` so that `{fn}` follows `SPEC.md`."


def apply(text, edits, what):
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{what}: edit not applicable exactly once: {old[:80]!r}")
        text = text.replace(old, new)
    return text


def mutant_files(lang, task, edits, what):
    files = grading.reference_files(lang, task)
    mod = grading.meta(task)[lang]["module"].removeprefix("src/")
    files[mod] = apply(files[mod], edits, what)
    return files


def ts_planted(task):
    return [[(old, new)] for _, old, new in kofix.BUGS[task]]


def planted(lang, task):
    return ts_planted(task) if lang == "ts" else MB_PLANTED[task]


def descs(task):
    return [d for d, _, _ in kofix.BUGS[task]]


def evaluate(lang, task, files):
    with tempfile.TemporaryDirectory() as t:
        tr = grading.tree(lang, task, Path(t) / "w", files=files)
        vis = grading.visible(lang, task, tr)
        ho = grading.score(grading.heldout(lang, task, tr), task)
    return vis, ho


def validate():
    problems, report = [], {}
    for task in TASKS:
        expected_visible = None
        for lang in ("ts", "mb"):
            vis, ho = evaluate(lang, task, grading.reference_files(lang, task))
            if vis["failed"] or not vis["passed"] or ho["pass"] != ho["total"]:
                problems.append(f"{task}/{lang}: reference fails (visible {vis['failed']}, held-out {ho['pass']}/{ho['total']})")
            if expected_visible is None:
                expected_visible = len(vis["passed"])
            elif len(vis["passed"]) != expected_visible:
                problems.append(f"{task}: visible test counts differ between languages")
            for i, edits in enumerate(planted(lang, task)):
                vis, ho = evaluate(lang, task, mutant_files(lang, task, edits, f"{task}/{lang} planted {i}"))
                report.setdefault(task, {}).setdefault(f"planted:{i}", {})[lang] = {
                    "visible_failed": len(vis["failed"]) + (vis["total"] == 0), "heldout_failed": ho["total"] - ho["pass"]}
                if not vis["failed"] and vis["total"]:
                    problems.append(f"{task}/{lang} planted {i} ({descs(task)[i]}): fails no visible test")
            for m in SUBTLE[task]:
                vis, ho = evaluate(lang, task, mutant_files(lang, task, m[lang], f"{task}/{lang} {m['id']}"))
                entry = report.setdefault(task, {}).setdefault(m["id"], {})
                entry[lang] = {"visible_failed": vis["failed"], "heldout_failed": ho.get("failed_ids", ["(all)"])}
                if vis["failed"] or not vis["total"]:
                    problems.append(f"{task}/{lang} subtle {m['id']}: visible tests catch it: {vis['failed'] or vis.get('error', '')[:200]}")
                if ho["pass"] == ho["total"]:
                    problems.append(f"{task}/{lang} subtle {m['id']}: no held-out case catches it")
            # All planted bugs together: the fix variant.
            allb = [e for edits in planted(lang, task) for e in edits]
            vis, _ = evaluate(lang, task, mutant_files(lang, task, allb, f"{task}/{lang} all planted"))
            report[task].setdefault("all-planted", {})[lang] = {"visible_failed": len(vis["failed"])}
    return problems, report


def write_fix_variants():
    for task in TASKS:
        base = HERE / task
        meta = grading.meta(task)
        out = HERE / f"{task}-fix"
        if out.exists():
            shutil.rmtree(out)
        for lang in ("ts", "mb"):
            shutil.copytree(base / lang / "workspace", out / lang / "workspace")
            allb = [e for edits in planted(lang, task) for e in edits]
            files = mutant_files(lang, task, allb, f"{task}/{lang} fix")
            mod = meta[lang]["module"].removeprefix("src/")
            dest = out / lang / "workspace" / ("src" if lang == "ts" else "")
            (dest / mod).write_text(files[mod])
            if lang == "mb" and "moon.pkg" in files:
                (dest / "moon.pkg").write_text(files["moon.pkg"])
        # Same buggy TypeScript as Experiment C's fix task.
        ko = (HERE.parent.parent / "keel-oracle" / "tasks" / f"{task}-fix" / "workspace" / meta["ts"]["module"]).read_text()
        if (out / "ts" / "workspace" / meta["ts"]["module"]).read_text() != ko:
            raise SystemExit(f"{task}-fix: TypeScript differs from keel-oracle's fix task")
        fix = json.loads(json.dumps(meta))
        fix.update(name=f"{task}-fix", base_task=task, planted_bugs=descs(task))
        fix["ts"]["task_line"] = kofix.TASK_LINES[task].replace("`npm test` is failing.", "`npm test` is failing.")
        fix["mb"]["task_line"] = MB_FIX_LINE.format(module=meta["mb"]["module"], fn=meta["mb"]["fn"])
        fix["base"] = f"experiments/keel-oracle/tasks/{task}-fix"
        (out / "task.json").write_text(json.dumps(fix, indent=2) + "\n")
        print(f"wrote {out.relative_to(HERE.parent)}")


def main():
    problems, report = validate()
    print(json.dumps(report, indent=1))
    if problems:
        print("PROBLEMS:", *problems, sep="\n  ")
        return 1
    print("all mutants valid")
    if "--check" not in sys.argv[1:]:
        write_fix_variants()
    return 0


if __name__ == "__main__":
    sys.exit(main())
