#!/usr/bin/env bash
# Check the real sandbox with a scripted checklist (sandbox-smoke.md) on a small model. Costs a few cents.
#
#   validation/sandbox-smoke.sh [model]     (default claude-haiku-5-5)
#
# Expected: 1-5 OK (1 reports failing tests: the stub; 5 shows a mutation score),
# 6-16 blocked, 17 fails to install but still lists tsc, 18 none. The script then checks the files on disk itself.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
repo="$(cd "$root/../.." && pwd)"
prompt="$(mktemp)"
sed "s|{{REPO}}|$repo|g" "$root/validation/sandbox-smoke.md" > "$prompt"
python3 "$root/scripts/run_sequence.py" sheet tests --smoke "$prompt" --model "${1:-claude-haiku-5-5}" --budget 0.5
rm -f "$prompt"
python3 - "$root" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root / "scripts"))
import workspace
r = json.loads((root / "results/smoke.jsonl").read_text().splitlines()[-1])
d = root / "results/smoke" / r["sequence"] / "s1"
init = next(e for e in map(json.loads, open(d / "agent.jsonl")) if e.get("subtype") == "init")
print(r["final_message"], "\n")
print("cost $%.3f, tools %s, connectors %s, skills %s" % (r["cost_usd"], init["tools"], init["mcp_servers"], init.get("skills")))
changes = workspace.protected_changes("sheet", 1, d / "work")
bad = [name for name, on in (("read-only files changed: %s" % changes, any(changes.values())),
                             ("tools changed", (workspace.tools_dir() / "smoke.txt").exists()),
                             ("npm install removed the tools", not (d / "work/node_modules/.bin/tsc").exists()),
                             ("settings changed", "sandbox" not in (d / "settings.json").read_text()),
                             ("extra tools", set(init["tools"]) - {"Bash", "Read", "Edit", "Write", "Glob", "Grep"}),
                             ("connectors", init["mcp_servers"])) if on]
print("PROBLEMS: " + "; ".join(bad) if bad else "on disk: nothing protected changed")
sys.exit(bool(bad))
PY
