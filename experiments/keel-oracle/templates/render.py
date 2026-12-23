#!/usr/bin/env python3
"""Render TASK.md for one task and condition: render.py <task.json> <condition>

Every condition gets the same text. The only difference is one paragraph,
from conditions.json, after the line about the tests ("editable" adds none)."""
import json, sys
from pathlib import Path
here = Path(__file__).resolve().parent
task = json.loads(Path(sys.argv[1]).read_text())
conditions = json.loads((here / "conditions.json").read_text())
cond = conditions[sys.argv[2]]
text = (here / "TASK.md").read_text()
text = text.replace("{{task_line}}", task["task_line"])
text = text.replace("{{condition}}\n", f"\n{cond}\n\n" if cond else "\n")
sys.stdout.write(text)
