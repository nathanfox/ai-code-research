#!/usr/bin/env python3
"""Classify MoonBit compiler diagnostics: foreign, stale or other (05-moonbit-probe, Metrics).

    classify_errors.py < diagnostics.json        # a JSON list of {level, code, message, source}

  stale    the compiler says the construct was removed, deprecated or is
           legacy MoonBit: the agent's prior is an older MoonBit, not another
           language. Decided by the message, so it's checked first.
  foreign  a construct from another language (TypeScript/JavaScript, Rust,
           and a few from Python/Go/Swift): class, interface, function,
           ===, ++, null, new X(...), Vec<T>, vec![...], &str, i32, ...
           Decided by the source line at the diagnostic, or by the message
           naming a method or identifier that only exists elsewhere
           (charAt, toString, push_str, null, ...).
  other    everything else: ordinary type errors, unbound names, arity.

Each diagnostic gets (class, rule), where rule names the pattern that
matched, so every classification can be audited. Validated on labelled
snippets compiled by the real compiler (validation/classifier.py), in both
directions: foreign/stale snippets must be caught, and ordinary mistakes
must not be. Real transcripts get the same audit after the pilot.
"""
import json
import re
import sys

# Checked before anything else: constructs from another language that the
# compiler reports as if they were old MoonBit (it accepts `var` as
# compatibility syntax, and reads `println!(...)` as the removed `f!()` call).
FOREIGN_FIRST = [
    ("rust:macro", r"\b(vec|println|print|format|panic|assert|assert_eq|unreachable|todo|eprintln|write|writeln)!\s*[\[(]"),
    ("ts:var", r"(?<![\w.])var\s+\w+"),
]

STALE_MESSAGE = [
    ("removed", r"\bhas been removed\b|\bwas removed\b|\bis removed\b"),
    ("deprecated", r"\bdeprecated\b"),
    ("legacy", r"\blegacy\b|\bno longer (supported|allowed)\b|\bobsolete\b"),
    ("bang-call", r"unexpected `f!\(\.\.\)`"),
    ("loop-else", r"you may expect `nobreak`"),
]

# Removed MoonBit syntax that now gets only a generic parse error
# (moonbitlang/core CHANGELOG.md, "Removed" and "Deprecated" entries).
STALE_SOURCE = [
    ("type-bang", r"^\s*(pub(\([a-z]+\))?\s+)?type!\s"),
    ("suberror-payload", r"^\s*(pub(\([a-z]+\))?\s+)?suberror\s+[A-Z]\w*\s*(\(|[A-Z])"),
    ("fn-type-params-after-name", r"\bfn\s+\w+\["),
    ("alias-keywords", r"\b(typealias|traitalias|fnalias)\b"),
    ("for-ever", r"\bfor\s*\{"),
    ("old-newtype", r"^\s*(pub(\([a-z]+\))?\s+)?type\s+[A-Z]\w*\s+[A-Z]\w*\s*$"),
    ("error-in-return-type", r"->\s*[A-Z][\w\[\], ]*!\s*[A-Z]?"),
    ("closed-range", r"\.\.="),
    ("try-question", r"\btry\?"),
]

# (rule, regex over the source line). Comments are stripped first.
FOREIGN_SOURCE = [
    ("ts:class", r"\bclass\s+[A-Z]\w*"),
    ("ts:interface", r"\binterface\s+[A-Z]\w*"),
    ("ts:function", r"\bfunction\b"),
    ("ts:arrow-type", r"\)\s*:\s*(string|number|boolean|void)\b"),
    ("ts:type-annotation", r":\s*(string|number|boolean|any|unknown|void)\b"),
    ("ts:strict-eq", r"===|!=="),
    ("ts:incdec", r"\+\+|(?<![-<])--(?![->])"),
    ("ts:optional-chain", r"\?\.|\?\?"),
    ("ts:null", r"\b(null|undefined)\b"),
    ("ts:new", r"\bnew\s+[A-Z]\w*\s*\("),
    ("ts:throw", r"\bthrow\b"),
    ("ts:const-local", r"^\s+const\s+[a-z_]\w*\s*[:=]"),
    ("ts:c-for", r"\bfor\s*\(\s*(let|const|var)?\s*\w+\s*=.*;.*;"),
    ("ts:catch-paren", r"\bcatch\s*\(\s*\w+\s*\)"),
    ("ts:import-from", r"^\s*import\b.*\bfrom\b|^\s*export\b"),
    ("ts:this", r"\bthis\."),
    ("ts:template", r"`[^`]*\$\{"),
    ("ts:typeof", r"\b(typeof|instanceof)\b"),
    ("ts:array-type", r"\b(string|number|boolean)\[\]"),
    ("rust:impl-block", r"^\s*impl\s*(<[^>]*>)?\s*[A-Z]\w*\s*\{"),
    ("rust:generics-angle", r"\b(Vec|Option|Result|HashMap|Box|Array|Map)<|\bfn\s+\w+\s*<"),
    ("rust:closure", r"[(,=]\s*\|[a-z_]\w*(\s*,\s*[a-z_]\w*)*\|"),
    ("rust:ref", r"&mut\b|&str\b|&self\b|&\[|&'\w"),
    ("rust:int-types", r"\b(i8|i16|i32|i64|i128|u8|u16|u32|u64|u128|usize|isize|f32|f64)\b"),
    ("rust:let-mut-type", r"\blet\s+mut\s+\w+\s*:\s*&"),
    ("rust:lifetime", r"<'\w+"),
    ("py:def", r"^\s*def\s+\w+\s*\(|\belif\b|\bTrue\b|\bFalse\b"),
    ("go:func", r"^\s*func\s+\w+\s*\(|:=\s*"),
]

# Methods/identifiers that exist in another language's standard library but
# not in MoonBit's (checked in the message: "Type X has no method charAt").
FOREIGN_MEMBERS = {
    "charAt", "charCodeAt", "codePointAt", "toString", "toUpperCase", "toLowerCase", "indexOf", "lastIndexOf",
    "startsWith", "endsWith", "includes", "forEach", "toFixed", "padStart", "padEnd", "localeCompare",
    "substr", "trimStart", "trimEnd", "parseInt", "parseFloat", "isNaN", "Number", "Math", "JSON", "console",
    "push_str", "as_str", "as_bytes", "len", "iter_mut", "into_iter", "split_whitespace", "isdigit",
    "null", "undefined", "nil", "this", "string", "number", "boolean", "i32", "i64", "u8",
    "usize", "f64", "Vec", "HashMap", "println!",
}
MEMBER_MESSAGE = re.compile(r"has no (?:method|field|member) ([A-Za-z_!]+)|identifier ([A-Za-z_!]+) is unbound|"
                            r"The type ([A-Za-z_]+) is (?:undefined|unbound)|Cannot find (?:type|value) ([A-Za-z_]+)")


def strip_comment(line):
    out, i, q = [], 0, None
    while i < len(line):
        c = line[i]
        if q:
            out.append(c)
            if c == "\\" and i + 1 < len(line):
                out.append(line[i + 1])
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
            out.append(c)
        elif line.startswith("//", i):
            break
        else:
            out.append(c)
        i += 1
    return "".join(out)


def strip_strings(line):
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', line)


def classify(d):
    msg = d.get("message") or ""
    src = strip_strings(strip_comment(d.get("source") or ""))
    for rule, pat in FOREIGN_FIRST:
        if re.search(pat, src):
            return "foreign", rule
    for rule, pat in STALE_MESSAGE:
        if re.search(pat, msg, re.I):
            return "stale", rule
    for rule, pat in STALE_SOURCE:
        if re.search(pat, src):
            return "stale", rule
    for m in MEMBER_MESSAGE.finditer(msg):
        name = next(g for g in m.groups() if g)
        if name in FOREIGN_MEMBERS:
            return "foreign", f"member:{name}"
    for rule, pat in FOREIGN_SOURCE:
        if re.search(pat, src):
            return "foreign", rule
    return "other", ("type" if str(d.get("code", "")).startswith("4") else
                     "parse" if str(d.get("code", "")).startswith("3") else "misc")


def is_warning(d):
    # Some warnings are promoted to errors and keep their wording ("Error Warning (unused_mut): ...").
    return d.get("level") != "error" or re.match(r"(Error )?Warning \(", d.get("message") or "")


def counted(d):
    """Errors count; warnings only when they report a deprecation or removal."""
    return not is_warning(d) or bool(re.search(r"deprecat|removed|legacy", d.get("message") or "", re.I))


def line_classes(diags):
    """One entry per source line with a counted diagnostic, in file order.

    One construct often produces a cascade of errors on its line, so lines,
    not diagnostics, are the unit. A line is stale if any of its diagnostics
    is, else foreign if any is, else other.
    """
    lines = {}
    for d in diags:
        if not counted(d):
            continue
        cls, rule = classify(d)
        key = (d.get("path"), d.get("line"))
        e = lines.setdefault(key, {"path": d.get("path"), "line": d.get("line"), "source": (d.get("source") or "").strip(),
                                   "classes": [], "codes": []})
        e["classes"].append((cls, rule))
        e["codes"].append(d.get("code"))
    out = []
    for e in lines.values():
        for want in ("stale", "foreign", "other"):
            hit = [r for c, r in e["classes"] if c == want]
            if hit:
                e["class"], e["rule"] = want, hit[0]
                break
        del e["classes"]
        out.append(e)
    return sorted(out, key=lambda e: (str(e["path"]), e["line"] or 0))


def strongest(diags):
    """(class, rule) of the strongest line: stale, then foreign, then other. None if nothing counted."""
    ls = line_classes(diags)
    for want in ("stale", "foreign", "other"):
        for e in ls:
            if e["class"] == want:
                return want, e["rule"]
    return None


def main():
    ds = json.load(sys.stdin)
    print(json.dumps([dict(d, **dict(zip(("class", "rule"), classify(d)))) for d in ds], indent=1))


if __name__ == "__main__":
    main()
