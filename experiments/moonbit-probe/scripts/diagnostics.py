"""Parse MoonBit compiler diagnostics out of command output, in either format.

  parse(text) -> [{"level", "code", "path", "line", "col", "message", "source"}]

Rendered (the default), one block per diagnostic:

    Error: [4014]
       ╭─[ /path/duration.mbt:8:17 ]
     8 │   let x : Int = "a"
       │                  ╰─── Expr Type Mismatch
            has type : String
    ───╯

JSON (--output-json): one {"$message_type":"diagnostic", ...} object per line,
with the source in "context" ("8 |  let x ...").

Agents often pipe output through head/tail, so a block may be cut short;
whatever was seen is kept. Also parses the summary line
"Failed with N warnings, M errors."
"""
import json
import re

HEAD = re.compile(r"^(Error|Warning): \[(\d+)\]\s*$")
LOC = re.compile(r"╭─\[\s*(.*?):(\d+):(\d+)\s*\]")
SRC = re.compile(r"^\s*(\d+)\s*│\s?(.*)$")
MSG = re.compile(r"╰─+\s(.*)$")
END = re.compile(r"^\s*─+╯\s*$")
SUMMARY = re.compile(r"Failed with (\d+) warnings?, (\d+) errors?")


def parse_rendered(text):
    out, cur, in_msg = [], None, False
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            if cur:
                out.append(cur)
            cur = {"level": m.group(1).lower(), "code": int(m.group(2)), "path": None, "line": None, "col": None,
                   "message": "", "source": ""}
            in_msg = False
            continue
        if cur is None:
            continue
        if END.match(line):
            out.append(cur)
            cur, in_msg = None, False
            continue
        m = LOC.search(line)
        if m and cur["path"] is None:
            cur["path"], cur["line"], cur["col"] = m.group(1), int(m.group(2)), int(m.group(3))
            continue
        m = MSG.search(line)
        if m and not in_msg:
            cur["message"] = m.group(1).strip()
            in_msg = True
            continue
        if in_msg:
            if line.strip() and not line.strip().startswith("│"):
                cur["message"] += "\n" + line.strip()
            continue
        m = SRC.match(line)
        if m and cur["line"] is not None and int(m.group(1)) == cur["line"]:
            cur["source"] = m.group(2)
    if cur:
        out.append(cur)
    return out


def parse_json_lines(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('{"$message_type"'):
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("$message_type") != "diagnostic":
            continue
        ln = col = None
        m = re.match(r"(\d+):(\d+)", d.get("loc") or "")
        if m:
            ln, col = int(m.group(1)), int(m.group(2))
        src = ""
        for c in (d.get("context") or "").splitlines():
            m = re.match(r"\s*(\d+)\s*\|(.*)$", c)
            if m and ln is not None and int(m.group(1)) == ln:
                src = m.group(2)
        out.append({"level": d.get("level"), "code": d.get("error_code"), "path": d.get("path"), "line": ln, "col": col,
                    "message": d.get("message") or "", "source": src})
    return out


def parse(text):
    return parse_rendered(text) + parse_json_lines(text)


def summary(text):
    m = SUMMARY.search(text)
    return (int(m.group(1)), int(m.group(2))) if m else None
