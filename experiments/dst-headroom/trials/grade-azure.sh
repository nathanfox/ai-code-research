#!/bin/bash
# Grades attempts with all schedules on an Azure VM, which it creates and deletes. Costs money: ask first.
#   trials/grade-azure.sh --yes results/runs/<id> results/runs/<id>=ClassTheFixAdded ...
# HOLD=<file>: keep the VM after grading, for reruns, until that file exists or 90 minutes have passed.
# It prints the folder to use as DEV_STATE for azure/vm-dev.sh sh.
# Only the bug's name and source.patch leave this machine. grade.json and grade.txt come back into each folder.
set -euo pipefail
[ "${1:-}" = --yes ] && [ $# -gt 1 ] || { sed -n 2,6p "$0"; exit 2; }
shift; runs=(); classes=(); for r in "$@"; do runs+=("$(cd "${r%%=*}" && pwd)"); case "$r" in *=*) classes+=("${r#*=}");; *) classes+=("");; esac; done
cd "$(dirname "$0")/.."
export DEV_STATE="$(mktemp -d)/state"; echo "DEV_STATE=$DEV_STATE"
trap 'azure/vm-dev.sh down; [ -z "$(az group list --tag purpose=dst-headroom --query "[].name" -o tsv)" ] || echo "ERROR: a VM group is left. Run azure/vm-run.sh --cleanup" >&2' EXIT
trap 'exit 130' INT TERM HUP
azure/vm-dev.sh up; azure/vm-dev.sh put
send() { for i in "${!runs[@]}"; do r="${runs[$i]}"; n=$(basename "$r"); echo "mkdir -p ~/runs/$n; base64 -d > ~/runs/$n/source.patch <<'P'"; base64 < "$r/source.patch"; echo P
  echo "echo '{\"bug\": \"$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bug"])' "$r/trial.json")\", \"classes\": [${classes[$i]:+\"${classes[$i]}\"}]}' > ~/runs/$n/trial.json"; done; }
send | azure/vm-dev.sh sh
azure/vm-dev.sh sh <<'IN'
set -euo pipefail; cd ~/dst; . azure/vm-docker.sh
cat > ~/env <<E
export DST_DOCKER="sudo docker" BOX_CPUS=$(nproc) BOX_MEMORY=28g
E
. ~/env; trials/setup.sh --grading > ~/setup.log 2>&1 || { tail -20 ~/setup.log; exit 1; }
setsid nohup bash -c '. ~/env; cd ~/dst/trials; python3 -u grade.py --jobs $(nproc) ~/runs/*; echo finished' > ~/grade.log 2>&1 < /dev/null &
IN
while sleep 60; do log="$(azure/vm-dev.sh sh <<<'cat ~/grade.log')" || continue; [ "$(tail -1 <<<"$log")" != finished ] || break
  azure/vm-dev.sh sh <<<'pgrep -f grade.py > /dev/null' || { echo "the grader stopped early" >&2; break; }; done
echo "$log"
azure/vm-dev.sh sh <<<'tar -C ~/runs -czf - $(cd ~/runs && ls -d */grade.*)' > "$DEV_STATE/out.tgz"
for r in "${runs[@]}"; do n=$(basename "$r"); tar -xzf "$DEV_STATE/out.tgz" -C "$(dirname "$r")" "$n/grade.json" "$n/grade.txt" || echo "no grade for $n" >&2; done
[ -z "${HOLD:-}" ] || { echo "graded, holding the VM until $HOLD exists"; for i in $(seq 540); do [ ! -e "$HOLD" ] || break; sleep 10; done; }
