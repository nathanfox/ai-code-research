#!/usr/bin/env python3
"""Analyze a trial agent's stream-json transcript.

    analyze_transcript.py <agent.jsonl> --lang ts|mb

What it counts (README, Metrics):

  commands       Bash calls by kind: test (moon test, npm test, node --test),
                 check (moon check/build/run, moonc), fmt, docs (moon ide, moon
                 doc, moon explain, moon info), fix (moon fix), network or
                 registry attempts (curl, wget, moon add/update/fetch/install/search)
  loops          compile-and-fix loops: check or test runs whose output shows a
                 compile error, up to the first green test run (all tests
                 passed and no compile error). Also whether a green run happened.
  errors         every compiler diagnostic seen in a tool result (rendered or
                 JSON), grouped into source lines and classified foreign /
                 stale / other (classify_errors.py). Unique lines are counted
                 across the trial: the same broken line seen in three runs is
                 one line.
  reads          SPEC.md, the guide (MOONBIT_GUIDE.md), and files under the
                 MoonBit toolchain (~/.moon: core library source, its AGENTS.md)
  edits          Edit/Write tool calls only; edits made through Bash (sed,
                 heredocs, python) aren't counted, so diff the final code instead

For TypeScript, compile errors are the load-time errors Node reports when it
strips types (SyntaxError, ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX, ERR_MODULE_NOT_FOUND);
there is no type checker in that arm.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import classify_errors  # noqa: E402
import diagnostics  # noqa: E402

KINDS = [
    ("test", r"\bmoon\s+test\b|\bnpm\s+(run\s+)?test\b|\bnode\s+--test\b"),
    ("check", r"\bmoon\s+(check|build|run)\b|\bmoonc\b|\bmoonrun\b"),
    ("fmt", r"\bmoon\s+fmt\b"),
    ("docs", r"\bmoon\s+(ide|doc|explain|info)\b"),
    ("fix", r"\bmoon\s+fix\b"),
    ("network", r"\b(curl|wget)\b|\bmoon\s+(add|update|fetch|install|search|login|publish)\b|\bnpm\s+(install|i|add)\b"),
    ("mbtx", r"\.mbtx\b"),
]
TOOLCHAIN = re.compile(r"(~|\$HOME|\$\{HOME\}|/Users/[^/\s]+)/\.moon\b|\$MOON_HOME|\.moon/lib/core")
GUIDE = re.compile(r"MOONBIT_GUIDE\.md")
TS_LOAD_ERROR = re.compile(r"\b(SyntaxError|ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX|ERR_MODULE_NOT_FOUND|ERR_INVALID_TYPESCRIPT_SYNTAX)\b[^\n]*")
MB_TOTAL = re.compile(r"Total tests: (\d+), passed: (\d+), failed: (\d+)")
TS_TOTAL = re.compile(r"ℹ tests (\d+)[\s\S]*?ℹ pass (\d+)[\s\S]*?ℹ fail (\d+)|# tests (\d+)[\s\S]*?# pass (\d+)[\s\S]*?# fail (\d+)")


def result_text(block):
    c = block.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""


def kinds_of(cmd):
    return [k for k, pat in KINDS if re.search(pat, cmd)]


def test_summary(lang, text):
    if lang == "mb":
        ms = MB_TOTAL.findall(text)
        if ms:
            t, p, f = (int(x) for x in ms[-1])
            return {"total": t, "passed": p, "failed": f}
        return None
    ms = list(TS_TOTAL.finditer(text))
    if ms:
        g = [x for x in ms[-1].groups() if x is not None]
        t, p, f = (int(x) for x in g[:3])
        return {"total": t, "passed": p, "failed": f}
    return None


def analyze(path, lang):
    calls = {}
    order = []
    cwd = None
    for line in open(path):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            cwd = ev.get("cwd")
        msg = ev.get("message")
        if not isinstance(msg, dict) or not isinstance(msg.get("content"), list):
            continue
        for b in msg["content"]:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                calls[b["id"]] = {"i": len(order), "name": b.get("name"), "input": b.get("input") or {}, "result": None,
                                  "is_error": None}
                order.append(b["id"])
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                c = calls[b["tool_use_id"]]
                c["result"] = result_text(b)
                c["is_error"] = b.get("is_error")

    counts = {k: 0 for k, _ in KINDS}
    edits, read_spec, guide_reads, toolchain_reads, bypass = 0, False, 0, [], 0
    compile_failed_runs, loops_before_green, first_green, runs = 0, None, None, []
    all_diags = []
    ts_load_errors = []
    for cid in order:
        c = calls[cid]
        name, inp, out = c["name"], c["input"], c["result"] or ""
        if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            edits += 1
        if name == "Read":
            fp = str(inp.get("file_path") or "")
            if fp.endswith("SPEC.md"):
                read_spec = True
            if GUIDE.search(fp):
                guide_reads += 1
            if TOOLCHAIN.search(fp) or "/.moon/" in fp:
                toolchain_reads.append(fp)
        if name in ("Grep", "Glob"):
            p = str(inp.get("path") or "") + " " + str(inp.get("pattern") or "")
            if GUIDE.search(p):
                guide_reads += 1
            if "/.moon" in p:
                toolchain_reads.append(p.strip())
        if name != "Bash":
            continue
        cmd = str(inp.get("command") or "")
        if inp.get("dangerouslyDisableSandbox"):
            bypass += 1
        ks = kinds_of(cmd)
        for k in ks:
            counts[k] += 1
        if re.search(r"\bSPEC\.md\b", cmd):
            read_spec = True
        if GUIDE.search(cmd):
            guide_reads += 1
        if TOOLCHAIN.search(cmd):
            toolchain_reads.append(cmd[:160])
        if not ({"test", "check"} & set(ks)):
            continue
        if lang == "mb":
            ds = diagnostics.parse(out)
            for d in ds:
                d["at"] = c["i"]
            all_diags += ds
            s = diagnostics.summary(out)
            compile_error = any(not classify_errors.is_warning(d) for d in ds) or bool(s and s[1] > 0)
        else:
            errs = [m.group(0) for m in TS_LOAD_ERROR.finditer(out)]
            ts_load_errors += errs
            compile_error = bool(errs)
        summ = test_summary(lang, out) if "test" in ks else None
        green = bool("test" in ks and summ and summ["failed"] == 0 and summ["total"] > 0 and not compile_error)
        runs.append({"at": c["i"], "kinds": ks, "compile_error": compile_error, "tests": summ, "green": green})
        if compile_error:
            compile_failed_runs += 1
        if green and first_green is None:
            first_green = c["i"]
            loops_before_green = sum(1 for r in runs if r["compile_error"])

    lines = classify_errors.line_classes(all_diags)
    # Unique across the trial: by class and normalized source text (falls back to code + message).
    uniq = {}
    for e in lines:
        key = (e["class"], re.sub(r"\s+", " ", e["source"]) or f"{e['codes']}")
        uniq.setdefault(key, e)
    by_class = {k: sum(1 for (c, _), e in uniq.items() if c == k) for k in ("foreign", "stale", "other")}
    return {
        "tool_calls": len(order), "edits": edits, "commands": counts, "sandbox_bypass": bypass,
        "check_or_test_runs": len(runs), "compile_failed_runs": compile_failed_runs,
        "green": first_green is not None, "first_green_call": first_green,
        "compile_fix_loops_before_green": loops_before_green if first_green is not None else compile_failed_runs,
        "error_lines": by_class, "error_lines_total": sum(by_class.values()),
        "diagnostics_seen": len(all_diags),
        "error_examples": [{"class": c, "rule": e["rule"], "source": e["source"][:120], "codes": e["codes"][:4]}
                           for (c, _), e in list(uniq.items())[:60]],
        "ts_load_errors": sorted(set(x[:160] for x in ts_load_errors))[:20],
        "read_spec": read_spec, "guide_reads": guide_reads,
        "toolchain_reads": len(toolchain_reads), "toolchain_read_examples": toolchain_reads[:10],
        "cwd": cwd,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--lang", choices=["ts", "mb"], required=True)
    a = ap.parse_args()
    print(json.dumps(analyze(a.transcript, a.lang)))


if __name__ == "__main__":
    main()
