#!/usr/bin/env python3
"""Validate classify_errors.py on labelled snippets compiled by the real compiler.

    python3 validation/classifier.py [-v]

Each snippet is one small file in its own module, labelled with the class
its strongest line should get (stale, then foreign, then other): foreign (another language's construct),
stale (older MoonBit), or other (an ordinary mistake in current MoonBit).
Snippets are compiled with the installed toolchain; diagnostics are parsed
from both output formats (rendered and --output-json) and must agree.
Prints a confusion matrix; exits 1 on any disagreement.

Both directions matter: every foreign or stale snippet must be caught, and
no ordinary mistake may be called foreign or stale. Real transcripts get the
same audit after the pilot (README, Validation).
"""
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import classify_errors  # noqa: E402
import diagnostics  # noqa: E402

ENV = dict(os.environ, PATH=os.path.expanduser("~/.moon/bin") + ":" + os.environ["PATH"])

# (label, snippet). A snippet without "fn " or a top-level keyword at its start
# is wrapped in a function body.
SNIPPETS = [
    # TypeScript / JavaScript.
    ("foreign", "class Counter {\n  n : Int\n}"),
    ("foreign", "interface Shape {\n  area() : Double\n}"),
    ("foreign", "function add(a : Int, b : Int) -> Int {\n  a + b\n}"),
    ("foreign", "let a = 1\nif a === 1 {\n  println(\"one\")\n}"),
    ("foreign", "let mut i = 0\ni++\nignore(i)"),
    ("foreign", "let s : String? = None\nlet n = s?.length()\nignore(n)"),
    ("foreign", "let s : String = null\nignore(s)"),
    ("foreign", "var x = 1\nignore(x)"),
    ("foreign", "let m = new Map()\nignore(m)"),
    ("foreign", "throw Failure(\"bad\")"),
    ("foreign", "for (let i = 0; i < 3; i = i + 1) {\n  ignore(i)\n}"),
    ("foreign", "let s = \"abc\"\nlet c = s.charAt(0)\nignore(c)"),
    ("foreign", "let s = \"abc\"\nprintln(s.toUpperCase())"),
    ("foreign", "let x : string = \"a\"\nignore(x)"),
    ("foreign", "let n = 1\nlet s = `n is ${n}`\nignore(s)"),
    ("foreign", "let xs = [1, 2]\nxs.forEach(x => println(x))"),
    ("foreign", "console.log(\"hi\")"),
    ("foreign", "let x = 1\nif typeof x == \"number\" {\n  println(\"n\")\n}"),
    # Rust.
    ("foreign", "struct P {\n  x : Int\n}\n\nimpl P {\n  fn get(self) -> Int {\n    self.x\n  }\n}"),
    ("foreign", "let v : Vec<Int> = []\nignore(v)"),
    ("foreign", "let v = vec![1, 2]\nignore(v)"),
    ("foreign", "println!(\"hi\")"),
    ("foreign", "fn f(s : &str) -> Int {\n  s.length()\n}"),
    ("foreign", "let x : i32 = 1\nignore(x)"),
    ("foreign", "let s = \"a\"\nlet t = s.push_str(\"b\")\nignore(t)"),
    ("foreign", "let xs = [1, 2]\nprintln(xs.len())"),
    ("foreign", "let xs = [1, 2]\nlet ys = xs.map(|x| x + 1)\nignore(ys)"),
    # Older MoonBit.
    ("stale", "fn g() -> Int raise {\n  1\n}\n\nfn f() -> Unit {\n  let r = try? g()\n  ignore(r)\n}"),
    ("stale", "let s = \"abcdef\"\nlet t = s.substring(start=1, end=3)\nignore(t)"),
    # From the fix pilot: here the compiler reports only a type mismatch, not the removal.
    ("stale", "fn g() -> Bool raise {\n  true\n}\n\nfn f() -> Unit {\n  let r : Result[Bool, Error] = try? g()\n  ignore(r)\n}"),
    ("stale", "let s = \"abcdef\"\nlet t = s[1:3].to_string()\nignore(t)"),
    ("stale", "let s = \"abcdef\"\nlet t = s.view(start_offset=1)\nignore(t)"),
    ("stale", "fn g() -> Int raise {\n  1\n}\n\nfn f() -> Int raise {\n  g!()\n}"),
    ("stale", "fn g() -> Int!Error {\n  1\n}"),
    ("stale", "type! ParseError String"),
    ("stale", "let mut i = 0\nwhile i < 3 {\n  i = i + 1\n} else {\n  println(\"done\")\n}"),
    ("stale", "suberror DurationError String"),
    ("stale", "suberror Bad(Int)"),
    ("stale", "for {\n  break\n}"),
    ("stale", "fn id[T](x : T) -> T {\n  x\n}"),
    ("stale", "typealias Num = Int"),
    ("stale", "#derive(Show)\nstruct P {\n  x : Int\n}"),
    ("stale", "let x = 1\nprintln(x.to_string() + \"\")\nlet xs = [1]\nprintln(xs.to_string())"),
    # Ordinary mistakes in current MoonBit.
    ("other", "let x : Int = \"a\"\nignore(x)"),
    ("other", "let y = undefined_thing(1)\nignore(y)"),
    ("other", "fn g(a : Int) -> Int {\n  a\n}\n\nfn f() -> Unit {\n  ignore(g(1, 2))\n}"),
    ("other", "let n = 5L\nlet m = n.frobnicate()\nignore(m)"),
    ("other", "fn f() -> Int {\n  \"text\"\n}"),
    ("other", "let x = 1\nx = 2\nignore(x)"),
    ("other", "let a : Int64 = 1\nlet b : Int = a\nignore(b)"),
    ("other", "let s = \"n=\" + 1\nignore(s)"),
    ("other", "let xs = [1, 2]\nlet i : Int64 = 0\nignore(xs[i])"),
    ("other", "let b = @bigint.BigInt::from_int(1)\nignore(b)"),
    ("other", "let m : Map[String, Int] = Map([])\nlet v : Int = m.get(\"a\")\nignore(v)"),
    ("other", "fn g() -> Int raise {\n  1\n}\n\nfn f() -> Int {\n  g()\n}"),
    ("other", "struct P {\n  x : Int\n}\n\nfn f(p : P) -> Int {\n  p.y\n}"),
    ("other", "let t = (1, 2)\nlet (a, b, c) = t\nignore(a)"),
    ("other", "let c : Char = \"abc\"[0]\nignore(c)"),
    ("other", "let j = @json.parse(\"1\")\nignore(j)"),
    ("other", "fn g(x~ : Int) -> Int {\n  x\n}\n\nfn f() -> Unit {\n  ignore(g(y=1))\n}"),
    ("other", "enum Color {\n  Red\n  Green\n}\n\nfn f(c : Color) -> Int {\n  match c {\n    Red => 1\n    Blue => 2\n  }\n}"),
]

TOP = ("fn ", "#derive", "typealias", "class ", "interface ", "function ", "struct ", "type", "enum ", "suberror ", "impl ", "pub ")


def wrap(s):
    if s.startswith(TOP):
        return s + "\n"
    body = "\n".join("  " + l if l else l for l in s.splitlines())
    return "///|\nfn f() -> Unit {\n" + body + "\n}\n"


def compile_snippet(code):
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        (d / "moon.mod").write_text('name = "check/snippet"\n\nversion = "0.1.0"\n\npreferred_target = "wasm-gc"\n')
        (d / "moon.pkg").write_text("")
        (d / "snippet.mbt").write_text(code)
        r1 = subprocess.run(["moon", "check", "--frozen"], cwd=d, env=ENV, capture_output=True, text=True, timeout=120)
        r2 = subprocess.run(["moon", "check", "--frozen", "--output-json"], cwd=d, env=ENV, capture_output=True, text=True,
                            timeout=120)
    return diagnostics.parse_rendered(r1.stdout + r1.stderr), diagnostics.parse_json_lines(r2.stdout + r2.stderr)


def main():
    verbose = "-v" in sys.argv[1:]
    conf = Counter()
    problems = []
    for label, snippet in SNIPPETS:
        code = wrap(snippet)
        rendered, js = compile_snippet(code)
        got_r = classify_errors.strongest(rendered) or ("none", "")
        got_j = classify_errors.strongest(js) or ("none", "")
        conf[(label, got_j[0])] += 1
        if got_j[0] != label or got_r[0] != got_j[0]:
            problems.append(f"{label:7} -> json {got_j}, rendered {got_r}: {snippet.splitlines()[0][:60]!r}\n"
                            + "\n".join(f"           {d['level']} {d['code']} {d['message'].splitlines()[0][:90]} | {d['source'].strip()[:50]}"
                                        for d in js[:4]))
        if verbose:
            print(label, got_j, snippet.splitlines()[0][:60])
    labels = ["foreign", "stale", "other"]
    print("label \\ got   " + "  ".join(f"{g:>8}" for g in labels + ["none"]))
    for l in labels:
        print(f"{l:13} " + "  ".join(f"{conf[(l, g)]:>8}" for g in labels + ["none"]))
    total = sum(conf.values())
    right = sum(conf[(l, l)] for l in labels)
    print(f"\n{right}/{total} agree")
    if problems:
        print("\nDISAGREEMENTS:", *problems, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
