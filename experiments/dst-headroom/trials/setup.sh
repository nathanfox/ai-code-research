#!/bin/bash
# Everything a fresh machine needs for trials, about 3 minutes. Uses the network. With --grading only what grade.py needs.
set -euo pipefail
cd "$(dirname "$0")/.."
./setup.sh; COYOTE_ONLY=1 ./setup9.sh
# Restores the projects' own tests once, so that grading works offline.
./box fetch <<'IN'
export V=old; bash /work/ownfair.sh restore; dotnet restore /work/h/pauses -p:HarnessTfm=net10.0 -v q
IN
[ "${1:-}" = --grading ] && exit
python3 trials/workspace.py templates
claude="$(python3 -c 'import sys; sys.path.insert(0, "trials"); import common; print(common.CLAUDE)')"
[ -x "$claude" ] || echo "MISSING: $claude. Copy the program of that Claude Code version there, for example from the VS Code extension's resources/native-binary/"
