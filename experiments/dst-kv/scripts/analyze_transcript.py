#!/usr/bin/env python3
"""Analyze an agent's stream-json transcript.

    python3 scripts/analyze_transcript.py <go|dotnet> <agent.jsonl>

Answers: did the agent *demonstrate* the bug (see a concrete consistency
violation or failing reproduction) before its first edit to the store's code?

Heuristic, so the matching evidence snippet is included for manual review:

  - "store edit" = an Edit/Write/MultiEdit tool call on the store's non-test
    source (kv/*.go except *_test.go, or src/DstKv.Kv/*.cs)
  - "evidence" = the output of a shell command (not one that only reads source
    or docs), before that edit, with a line that reports either a checker
    violation ("<invariant>: <detail>", "VIOLATION", "lowest failing seed: N")
    or a failing Go test that compiled ("--- FAIL" without build errors).
    Lines that look like source or docs (format verbs, Go syntax, markdown)
    never count, so printing a chaos test's source alongside a test run is not evidence.

Also counts how the agent used the harness (simulator runs, chaos runs, other
test runs).
"""

import json
import re
import sys

# The history checker's invariant names (go/history/history.go and the .NET
# History). A violation prints as "<invariant>: <detail>".
INVARIANTS = ("no-stale-read", "monotonic-reads", "write-order", "valid-read", "unique-timestamp")

# A line of program output that reports a violation: the simulator's
# "VIOLATION ..." / "lowest failing seed: N", or a checker message
# "<invariant>: <detail>" (as printed by the simulator, a test's t.Fatalf, or
# the agent's own tooling).
VIOLATION_LINE = re.compile(
    r"\bVIOLATION\b|lowest failing seed: \d|\b(?:" + "|".join(map(re.escape, INVARIANTS)) + r"): \S")

# Lines that are source code or docs that merely mention a violation:
# format verbs or C# interpolation, logging/assert calls, Go/C# syntax,
# comments, markdown.
SOURCE_LINE = re.compile(
    r"%[-+# 0-9.*]*[a-zA-Z]"
    r"|\b(?:fmt|t|b|tb|log|errors|h|r|s)\.[A-Z]\w*\("
    r"|\b(?:Sprintf|Errorf|Fatalf|Printf|Logf|Fatal|Error)\("
    r"|\$\"|\{[A-Za-z_][\w.]*\}|\b(?:Assert|Console|Trace)\.\w+\(|=>|\bvar\b"
    r"|Violation\{|new Violation\(|Invariant:|Detail:"
    r"|//|:=|\bfunc\b|\breturn\b"
    r"|`|^\s*[|#>*-]\s")


def is_store_source(lang, path):
    path = path.replace("\\", "/")
    if lang == "go":
        return "/kv/" in "/" + path and path.endswith(".go") and not path.endswith("_test.go")
    return "/src/DstKv.Kv/" in "/" + path and path.endswith(".cs")


def result_text(block):
    c = block.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""


def classify_command(lang, cmd):
    if lang == "go":
        if "cmd/dst" in cmd or re.search(r"go test\b.*\./sim", cmd):
            return "dst"
        if "realenv" in cmd or "TestChaos" in cmd:
            return "chaos"
        if "go test" in cmd:
            return "test"
    else:
        if "DstKv.Dst" in cmd or "SimTests" in cmd:
            return "dst"
        if "ChaosTests" in cmd:
            return "chaos"
        if "dotnet test" in cmd:
            return "test"
    return None


def counts_as_evidence(name, inp):
    """Only program output counts. Reading docs (which mention the invariant
    names in prose) does not. Reading source is fine: evidence_in skips lines
    that look like source, and agents often print a saved test log together
    with source files (`cat $TMPDIR/out.txt server/server.go`)."""
    if name != "Bash":
        return False
    cmd = inp.get("command", "")
    # Anything that runs code (tests, the simulator) counts, even if the
    # command line also names a source file (e.g. gofmt -w x_test.go && go test).
    if re.search(r"\b(go (test|run)|dotnet (test|run))\b", cmd):
        return True
    if re.search(r"\.(md|csproj|py)\b", cmd):
        return False
    if re.search(r"\b(grep|rg)\b[^|;&]*\s-[a-zA-Z]*[rR]", cmd):
        return False  # recursive grep over the source tree
    return True


BUILD_FAILURE = ("[build failed]", "setup failed", "undefined:", "syntax error", "cannot use ", "declared and not used")


def is_output_line(line):
    return not SOURCE_LINE.search(line)


def evidence_in(text):
    """A snippet of program output that shows the bug, or None.

    Matches line by line, so a command that both runs a test and prints source
    (e.g. `go test ... & cat chaos_test.go`) counts only for what the program
    printed, not for a t.Fatalf("consistency violation: %s") in the source."""
    lines = text.splitlines()
    # A test that fails (and compiles) counts as a reproduction.
    if not any(m in text for m in BUILD_FAILURE):
        for i, line in enumerate(lines):
            if line.lstrip().startswith("--- FAIL") and is_output_line(line):
                return "\n".join(lines[max(0, i - 3): i + 6])
    for i, line in enumerate(lines):
        if VIOLATION_LINE.search(line) and is_output_line(line):
            return "\n".join(lines[max(0, i - 3): i + 6])
    return None


def analyze(lang, path):
    calls = {}          # tool_use id -> (index, name, input)
    order = 0
    first_edit = None   # index of first store-source edit
    evidence = None     # (index, kind, snippet)
    runs = {"dst": 0, "chaos": 0, "test": 0}
    tool_calls = 0

    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = ev.get("message")
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    order += 1
                    tool_calls += 1
                    name, inp = block.get("name", ""), block.get("input") or {}
                    calls[block.get("id")] = (order, name, inp)
                    if name in ("Edit", "Write", "MultiEdit") and is_store_source(lang, inp.get("file_path", "")):
                        if first_edit is None:
                            first_edit = order
                    if name == "Bash":
                        kind = classify_command(lang, inp.get("command", ""))
                        if kind:
                            runs[kind] += 1
                elif block.get("type") == "tool_result":
                    idx, name, inp = calls.get(block.get("tool_use_id"), (None, "", {}))
                    if idx is None or block.get("is_error"):
                        continue
                    if first_edit is not None and idx > first_edit:
                        continue
                    if evidence is None and counts_as_evidence(name, inp):
                        snippet = evidence_in(result_text(block))
                        if snippet:
                            kind = (classify_command(lang, inp.get("command", "")) or "other") if name == "Bash" else name
                            evidence = (idx, kind, snippet)

    return {
        "tool_calls": tool_calls,
        "harness_runs": runs,
        "first_store_edit_at": first_edit,
        "demonstrated_before_fix": evidence is not None and (first_edit is None or evidence[0] < first_edit),
        "evidence_at": evidence[0] if evidence else None,
        "evidence_source": evidence[1] if evidence else None,
        "evidence_snippet": evidence[2] if evidence else None,
    }


if __name__ == "__main__":
    print(json.dumps(analyze(sys.argv[1], sys.argv[2])))
