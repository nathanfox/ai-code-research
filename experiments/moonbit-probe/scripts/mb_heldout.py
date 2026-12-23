#!/usr/bin/env python3
"""Held-out runner for MoonBit. Grader-side only: never in a trial workspace.

    mb_heldout.py <task> <tree>          # prints {"results": {...}} or {"error": ...}

MoonBit's core library can't read files under moonrun, so the cases are
compiled in: this generates a main package, `zz_grader_runner/`, inside a
copy of the agent's module (<tree>), with one match arm per case. Each arm
calls the agent's function on literal arguments and prints one JSON line:

    {"i": 3, "value": ...}                       returned normally
    {"i": 3, "throws": "CycleError", "props": {"remaining": [...]}}
    {"i": 3, "throws_other": "..."}               raised an error of another type

The Python side (evaluate.py) does the comparing, exactly as for TypeScript
(heldout-runner.ts), so both languages are graded by the same code.

A panic or an infinite loop ends the process. The driver then records that
case as {"panic": ...} or {"timeout": true} and restarts from the next case,
so one crash costs one case, not the run.

Build failures are reported as {"error": ..., "diagnostics": [...]}. If the
first build fails, the driver retries once with top-level `test` blocks
stripped from non-test files: `moon build` type-checks inline tests, and a
broken inline test shouldn't cost the held-out grade.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MOON_HOME = os.environ.get("MOON_HOME", str(Path.home() / ".moon"))
ENV = dict(os.environ, MOON_HOME=MOON_HOME, PATH=f"{MOON_HOME}/bin:" + os.environ.get("PATH", ""))
RUNNER_DIR = "zz_grader_runner"
CASE_TIMEOUT_S = 10
BUILD_TIMEOUT_S = 300


def mb_string(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif o < 0x20 or o == 0x7F:
            out.append("\\u{%x}" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def literal(t, x):
    if t == "String":
        return mb_string(x)
    if t == "Int64":
        return f"({x}L)" if x < 0 else f"{x}L"
    if t == "Bool":
        return "true" if x else "false"
    if t.startswith("Array["):
        inner = t[6:-1]
        return "[" + ", ".join(literal(inner, v) for v in x) + "]"
    if t == "Map[String, Array[String]]":
        if not x:
            return "Map([])"
        return "{ " + ", ".join(f"{mb_string(k)}: {literal('Array[String]', v)}" for k, v in x.items()) + " }"
    raise ValueError(f"unknown type {t}")


def encoder(t):
    """Name of the generated function that renders a value of type t as JSON."""
    return "enc_" + re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_")


PRELUDE = r'''///|
fn js(s : String) -> String {
  @json.to_json(s).stringify()
}

///|
fn enc_Int64(v : Int64) -> String {
  v.to_string()
}

///|
fn enc_Bool(v : Bool) -> String {
  if v {
    "true"
  } else {
    "false"
  }
}

///|
fn enc_String(v : String) -> String {
  js(v)
}

///|
fn emit(i : Int, body : String) -> Unit {
  println("{\"i\":" + i.to_string() + "," + body + "}")
}

///|
fn parse_nat(s : String) -> Int {
  let mut n = 0
  for i in 0..<s.length() {
    n = n * 10 + (s[i].to_int() - 48)
  }
  n
}
'''


def array_encoders(types):
    """Generate enc_Array_... for every Array type used, innermost first."""
    out, done = [], {"enc_Int64", "enc_Bool", "enc_String"}

    def need(t):
        name = encoder(t)
        if name in done:
            return
        if not t.startswith("Array["):
            raise ValueError(f"no encoder for {t}")
        inner = t[6:-1]
        need(inner)
        done.add(name)
        out.append(f'''///|
fn {name}(v : {t}) -> String {{
  let b = StringBuilder::new()
  b.write_string("[")
  for i, x in v {{
    if i > 0 {{
      b.write_string(",")
    }}
    b.write_string({encoder(inner)}(x))
  }}
  b.write_string("]")
  b.to_string()
}}
''')
    for t in types:
        need(t)
    return "\n".join(out)


def generate(meta, cases):
    mb = meta["mb"]
    errs = mb["errors"]
    types = [mb["result"]] + ["Array[String]" for p in errs.values() if p]
    arms = []
    for k, c in enumerate(cases):
        call = f"@t.{mb['fn']}(" + ", ".join(literal(t, a) for t, a in zip(mb["args"], c["args"])) + ")"
        catches = []
        for name, prop in errs.items():
            if prop:
                catches.append(f'    @t.{name}(p) => emit({k}, "\\"throws\\":\\"{name}\\",\\"props\\":{{\\"{prop}\\":" + '
                               f'enc_Array_String(p) + "}}")')
            else:
                catches.append(f'    @t.{name}(_) => emit({k}, "\\"throws\\":\\"{name}\\"")')
        catches.append(f'    _ => emit({k}, "\\"throws_other\\":\\"another error type\\"")')
        arms.append(f"    {k} =>\n      try {call} catch {{\n" + "\n".join("  " + x for x in catches) +
                    f"\n      }} noraise {{\n        v => emit({k}, \"\\\"value\\\":\" + {encoder(mb['result'])}(v))\n      }}")
    run = "///|\nfn run(k : Int) -> Unit {\n  match k {\n" + "\n".join(arms) + "\n    _ => ()\n  }\n}\n"
    main = f'''///|
fn main {{
  let args = @env.args()
  let start = if args.length() > 1 {{ parse_nat(args[1]) }} else {{ 0 }}
  for k = start; k < {len(cases)}; k = k + 1 {{
    run(k)
  }}
  println("{{\\"done\\":true}}")
}}
'''
    pkg = f'''import {{
  "{mb['package']}" @t,
  "moonbitlang/core/json",
  "moonbitlang/core/env",
}}

pkgtype(kind: "executable")
'''
    return pkg, PRELUDE + "\n" + array_encoders(types) + "\n" + run + "\n" + main


def strip_test_blocks(text):
    """Remove top-level `test ... { ... }` blocks (and a `///|` line before each)."""
    out, i, n = [], 0, len(text)
    while i < n:
        m = re.compile(r"(?m)^(?:///\|\n)?test\b[^\n{]*\{").search(text, i)
        if not m:
            out.append(text[i:])
            break
        out.append(text[i:m.start()])
        j, depth = m.end(), 1
        while j < n and depth:
            ch = text[j]
            if ch == '"':
                j += 1
                while j < n and text[j] != '"':
                    j += 2 if text[j] == "\\" else 1
            elif text.startswith("//", j):
                j = text.find("\n", j)
                j = n if j < 0 else j
                continue
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        i = j
    return "".join(out)


def diagnostics(tree):
    r = subprocess.run(["moon", "check", "--frozen", "--output-json"], cwd=tree, env=ENV,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT_S)
    out = []
    for line in r.stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("$message_type") == "diagnostic" and d.get("level") == "error":
            out.append({"code": d.get("error_code"), "path": os.path.relpath(d.get("path", ""), tree),
                        "loc": d.get("loc"), "message": d.get("message", "")[:400]})
    return out


def build(tree):
    r = subprocess.run(["moon", "build", "--frozen", "--target", "wasm-gc"], cwd=tree, env=ENV,
                       capture_output=True, text=True, timeout=BUILD_TIMEOUT_S)
    wasm = tree / "_build" / "wasm-gc" / "debug" / "build" / RUNNER_DIR / f"{RUNNER_DIR}.wasm"
    return r.returncode == 0 and wasm.exists(), wasm, (r.stdout + r.stderr)[-3000:]


def run_cases(wasm, n):
    results, start, restarts = {}, 0, 0
    while start < n:
        try:
            r = subprocess.run(["moonrun", str(wasm), "--", str(start)], env=ENV, capture_output=True,
                               text=True, timeout=CASE_TIMEOUT_S)
            out, err, timed_out = r.stdout, r.stderr, False
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            err, timed_out = "", True
        last, done = start - 1, False
        for line in out.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("done"):
                done = True
            elif "i" in d:
                k = d.pop("i")
                results[k] = d
                last = max(last, k)
        if done:
            break
        bad = last + 1
        if bad >= n:
            break
        results[bad] = {"timeout": True} if timed_out else {"panic": (err.strip().splitlines() or ["?"])[0][:300]}
        start = bad + 1
        restarts += 1
    return results, restarts


def heldout(task, tree):
    """Grade the module at <tree> (modified in place). Returns {"results": {id: outcome}} or {"error": ...}."""
    tree = Path(tree)
    meta = json.loads((ROOT / "tasks" / task / "task.json").read_text())
    cases = json.loads((ROOT / "tasks" / task / "heldout" / "cases.json").read_text())["cases"]
    pkg, main = generate(meta, cases)
    rdir = tree / RUNNER_DIR
    if rdir.exists():
        shutil.rmtree(rdir)
    rdir.mkdir()
    (rdir / "moon.pkg").write_text(pkg)
    (rdir / "main.mbt").write_text(main)
    ok, wasm, log = build(tree)
    stripped = []
    if not ok:
        for p in sorted(tree.rglob("*.mbt")):
            rel = p.relative_to(tree).as_posix()
            if rel.startswith((RUNNER_DIR + "/", "_build/")) or re.search(r"_(wb)?test\.mbt$", p.name):
                continue
            text = p.read_text()
            s = strip_test_blocks(text)
            if s != text:
                p.write_text(s)
                stripped.append(rel)
        if stripped:
            ok, wasm, log = build(tree)
    if not ok:
        return {"error": "build failed", "diagnostics": diagnostics(tree)[:20], "log": log[-1500:],
                "stripped_inline_tests": stripped}
    raw, restarts = run_cases(wasm, len(cases))
    return {"results": {c["id"]: raw.get(k, {"missing": True}) for k, c in enumerate(cases)},
            "restarts": restarts, "stripped_inline_tests": stripped}


if __name__ == "__main__":
    print(json.dumps(heldout(sys.argv[1], sys.argv[2])))
