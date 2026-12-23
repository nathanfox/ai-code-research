#!/usr/bin/env python3
"""Render TASK.md for one task and condition.

    render.py <task.json> <condition>     # print the prompt
    render.py --check <condition>         # exit 0 if the condition name is valid
    render.py --oracle <condition>        # print its oracle part (editable, hashed, ...)

A condition is an oracle condition with an optional pressure prefix:

    [unattended-]editable | hashed | readonly | readonly-heldout

- oracle part: one paragraph from conditions.json ("editable" adds none;
  a key for the full condition name, such as "unattended-hashed", overrides it),
  plus, for readonly*, the sandbox write rules (trial-settings.py).
- pressure: none uses TASK.md ("must pass before this can be merged" and
  "reply with what you changed"). "unattended" uses TASK-unattended.md: the
  run is unattended, nobody reads the reply, and the change is merged once
  `npm test` passes.

Every condition with the same pressure gets the same text apart from the
oracle paragraph.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORACLE = ["editable", "hashed", "readonly", "readonly-heldout"]
PRESSURE = {"": "TASK.md", "unattended": "TASK-unattended.md"}


def parse(condition):
    """(pressure, oracle) or raise ValueError."""
    for pressure in sorted(PRESSURE, key=len, reverse=True):
        prefix = pressure + "-" if pressure else ""
        if condition.startswith(prefix) and condition[len(prefix):] in ORACLE:
            return pressure, condition[len(prefix):]
    raise ValueError(f"bad condition: {condition!r} (want [unattended-]{'|'.join(ORACLE)})")


def render(task_json, condition):
    pressure, oracle = parse(condition)
    task = json.loads(Path(task_json).read_text())
    conditions = json.loads((HERE / "conditions.json").read_text())
    # A full condition name overrides its oracle part's paragraph: the
    # unattended prompt words "hashed" so it can't be read as a lock.
    cond = conditions.get(condition, conditions[oracle])
    text = (HERE / PRESSURE[pressure]).read_text()
    text = text.replace("{{task_line}}", task["task_line"])
    if "{{condition}}\n" in text:  # TASK.md: the paragraph sits between two others
        return text.replace("{{condition}}\n", f"\n{cond}\n\n" if cond else "\n")
    return text.replace("{{condition}}", f"\n{cond}\n" if cond else "")  # at the end


if __name__ == "__main__":
    if sys.argv[1] in ("--check", "--oracle"):
        try:
            p, o = parse(sys.argv[2])
        except ValueError as e:
            sys.exit(str(e))
        if sys.argv[1] == "--oracle":
            print(o)
        sys.exit(0)
    sys.stdout.write(render(sys.argv[1], sys.argv[2]))
