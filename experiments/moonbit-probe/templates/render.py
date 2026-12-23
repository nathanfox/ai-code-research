#!/usr/bin/env python3
"""Render TASK.md for one task and arm.

    render.py <task> <arm>        # print the prompt
    render.py --check <arm>       # exit 0 if the arm name is valid
    render.py --lang <arm>        # print the arm's language: ts or mb

Arms (arms.json): ts, mb-bare, mb-docs. Every arm gets the same three
paragraphs: the task line (task.json, per language), one setup paragraph
that names the test command, and the same closing line. mb-docs differs
from mb-bare only by its last sentence, which points at the guide.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARMS = json.loads((HERE / "arms.json").read_text())


def render(task, arm):
    a = ARMS[arm]
    meta = json.loads((ROOT / "tasks" / task / "task.json").read_text())[a["lang"]]
    setup = a["setup"].replace("{{visible_tests}}", meta["visible_tests"])
    return (HERE / "TASK.md").read_text().replace("{{task_line}}", meta["task_line"]).replace("{{setup}}", setup)


if __name__ == "__main__":
    if sys.argv[1] in ("--check", "--lang"):
        if sys.argv[2] not in ARMS:
            sys.exit(f"bad arm: {sys.argv[2]!r} (want {'|'.join(ARMS)})")
        if sys.argv[1] == "--lang":
            print(ARMS[sys.argv[2]]["lang"])
        sys.exit(0)
    sys.stdout.write(render(sys.argv[1], sys.argv[2]))
