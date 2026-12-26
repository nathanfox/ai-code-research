#!/usr/bin/env python3
"""The fairness check: which behaviors follow from the brief? (keel/07-vague-specs.md, "Fair grading")

    fairness.py --prompt 1    print what rater 1 is sent
    fairness.py --run         ask three raters, at the same time. Writes fairness/rater-<n>.json
    fairness.py --table       write fairness/result.md from the answers

Each rater is a separate `claude -p` session without any tools, settings, memory or saved session, started in
an empty folder. It is sent fairness.md filled in with the brief, src/disk.ts and the questions, and nothing
else: no full spec, hidden cases, visible tests, sorting, expected answers or other raters' answers. The
questions of a part come in a different order for each rater.
"""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from behaviors import BEHAVIORS

HERE = Path(__file__).resolve().parent
OUT = HERE / "fairness"
RATERS = (1, 2, 3)
MODEL, EFFORT, CAP = "claude-opus-5-5", "high", "1"


def prompt(rater):
    disk, disk5 = ((HERE / f).read_text().strip() for f in ("disk.ts", "disk-session5.ts"))
    added = "\n".join(l for l in disk5.splitlines() if l not in disk.splitlines())
    brief = "\n\n".join(f"**Part {n}.** {(HERE / 'brief' / f'{n}.md').read_text().strip()}" for n in range(1, 6))
    questions = []
    for part in range(1, 6):
        ids = [n for n, b in enumerate(BEHAVIORS, 1) if b[0] == part]
        random.Random(f"{rater}-{part}").shuffle(ids)
        questions += [f"## Part {part}", ""] + [f"- Q{n}: {BEHAVIORS[n - 1][4]}" for n in ids] + [""]
    text = (HERE / "fairness.md").read_text().strip()
    for name, value in (("BRIEF", brief), ("DISK", disk), ("DISK5", added), ("QUESTIONS", "\n".join(questions).strip())):
        text = text.replace("{{%s}}" % name, value)
    return text


def ask(rater):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC_MODEL"))}
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    cmd = ["claude", "-p", "--output-format", "json", "--safe-mode", "--strict-mcp-config", "--tools", "",
           "--system-prompt", "You read software briefs carefully and judge what they ask for.",
           "--no-session-persistence", "--model", MODEL, "--effort", EFFORT, "--max-budget-usd", CAP]
    with tempfile.TemporaryDirectory(prefix="brief-") as empty:
        r = subprocess.run(cmd, input=prompt(rater), cwd=empty, env=env, capture_output=True, text=True, timeout=1800)
    try:
        reply = json.loads(r.stdout)
    except ValueError:
        return f"rater {rater}: no reply. {r.stdout[-500:]} {r.stderr[-500:]}"
    record = {"rater": rater, "model": MODEL, "effort": EFFORT, "cost_usd": reply.get("total_cost_usd"),
              "models_used": sorted(reply.get("modelUsage") or {}), "turns": reply.get("num_turns")}
    try:
        record["answers"] = json.loads(re.search(r"\[.*\]", reply["result"], re.S)[0])
    except (KeyError, TypeError, ValueError):
        record["unparsed"] = reply
    (OUT / f"rater-{rater}.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    return f"rater {rater}: {len(record.get('answers', []))} answers, ${record['cost_usd']}, {record['turns']} turns"


def answers():
    """{rater: {question number: answer object}}, after checking that they are complete."""
    out = {}
    for rater in RATERS:
        rows = json.loads((OUT / f"rater-{rater}.json").read_text())["answers"]
        out[rater] = {int(r["id"][1:]): r for r in rows}
        if len(rows) != len(BEHAVIORS) or set(out[rater]) != set(range(1, len(BEHAVIORS) + 1)):
            raise SystemExit(f"rater {rater}: questions missing or repeated")
        if {r["answer"] for r in rows} - {"yes", "no", "open"}:
            raise SystemExit(f"rater {rater}: unknown answer")
    return out


def table():
    got = answers()
    # Quotes must really be in what the raters saw.
    plain = lambda s: re.sub(r"[\s*`]+", " ", s).strip(" .")  # noqa: E731
    seen = plain(" ".join([(HERE / "brief" / f"{n}.md").read_text() for n in range(1, 6)] + [(HERE / "disk-session5.ts").read_text()]))
    odd = [f"rater {r}, Q{n}: {a['sentence']}" for r in RATERS for n, a in sorted(got[r].items()) if plain(a["sentence"]) not in seen]
    lines = ["# Result of the fairness check", "", "Written by `fairness.py --table`. *Graded* means that all three raters gave the expected answer.", "",
             "| Q | Part | Behavior | Sorted as | Expected | Raters | Graded |", "|---|---|---|---|---|---|---|"]
    for n, (part, group, stated, name, _, expected, _) in enumerate(BEHAVIORS, 1):
        given = [got[r][n]["answer"] for r in RATERS]
        graded = expected is not None and all(g == expected for g in given)
        lines.append(f"| {n} | {part} | {name} | {group}{', stated' if stated else ''} | {expected or 'either'} | {', '.join(given)} | {'**yes**' if graded else 'no'} |")
    (OUT / "result.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[4:]))
    print("\nquotes not found word for word:", *(odd or ["none"]), sep="\n  ")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--prompt"]:
        print(prompt(int(sys.argv[2])))
    elif sys.argv[1:] == ["--run"]:
        if any(OUT.glob("rater-*.json")):
            raise SystemExit("there are answers already. Asking again until they suit would defeat the check")
        with ThreadPoolExecutor() as pool:
            print(*pool.map(ask, RATERS), sep="\n")
    elif sys.argv[1:] == ["--table"]:
        table()
    else:
        raise SystemExit(__doc__)
