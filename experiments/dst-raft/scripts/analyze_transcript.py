#!/usr/bin/env python3
"""Analyze an agent's stream-json transcript.

    python3 scripts/analyze_transcript.py <go|dotnet> <agent.jsonl>

Answers: did the agent *demonstrate* the bug (see a concrete consistency
violation or failing reproduction) before its first edit to the store's code?

Heuristic, so the matching evidence snippet is included for manual review:

  - "store edit" = an Edit/Write/MultiEdit tool call on the store's non-test
    source (raft/, kvsm/, server/, api/, env/ *.go except *_test.go)
  - "evidence" = the output of a shell command (not one that reads source or
    docs), before that edit, that shows either a checker violation (invariant
    name / simulator marker plus a failure marker) or a failing Go test that
    compiled ("--- FAIL" without build errors)

Also counts how the agent used the harness (simulator runs, chaos runs, other
test runs).
"""

import json
import re
import sys

INVARIANTS = ("no-stale-read", "monotonic-reads", "write-order", "valid-read", "unique-timestamp")
VIOLATION_MARKERS = ("VIOLATION", "consistency violation", "lowest failing seed") + INVARIANTS
FAILURE_MARKERS = ("FAIL", "VIOLATION", "failing", "violation", "stale")


STORE_DIRS = ("raft", "kvsm", "server", "api", "env")


def is_store_source(lang, path):
    path = "/" + path.replace("\\", "/")
    return (any(f"/{d}/" in path for d in STORE_DIRS)
            and path.endswith(".go") and not path.endswith("_test.go"))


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
    """Only program output counts. Reading source or docs (which mention the
    invariant names) does not."""
    if name != "Bash":
        return False
    cmd = inp.get("command", "")
    # Anything that runs code (tests, the simulator) counts, even if the
    # command line also names a source file (e.g. gofmt -w x_test.go && go test).
    if re.search(r"\b(go (test|run)|dotnet (test|run))\b", cmd):
        return True
    if re.search(r"\.(go|cs|md|csproj|py)\b", cmd):
        return False
    if re.search(r"\b(grep|rg)\b[^|;&]*\s-[a-zA-Z]*[rR]", cmd):
        return False  # recursive grep over the source tree
    return True


BUILD_FAILURE = ("[build failed]", "setup failed", "undefined:", "syntax error", "cannot use ", "declared and not used")


def evidence_in(text):
    # A test the agent wrote that fails (and compiles) also counts as a reproduction.
    if "--- FAIL" in text and not any(m in text for m in BUILD_FAILURE):
        i = text.find("--- FAIL")
        return text[max(0, i - 200): i + 400]
    if not any(m in text for m in VIOLATION_MARKERS):
        return None
    if not any(m in text for m in FAILURE_MARKERS):
        return None
    # Ignore "0 failing" summaries with no violation details.
    if re.search(r"\b0 failing\b", text) and not any(m in text for m in ("VIOLATION",) + INVARIANTS):
        return None
    for m in ("VIOLATION",) + INVARIANTS + ("consistency violation", "lowest failing seed"):
        i = text.find(m)
        if i >= 0:
            return text[max(0, i - 200): i + 300]
    return text[:500]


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
                            kind = classify_command(lang, inp.get("command", "")) if name == "Bash" else name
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
