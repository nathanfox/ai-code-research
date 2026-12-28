#!/bin/bash
# Runs on the Azure VM: the PawPrint sweep in the same locked-down containers as on the Mac.
set -euo pipefail
cd "$(dirname "$0")/.."
trap 'echo $? > ~/session.done' EXIT
. azure/vm-docker.sh
export DST_DOCKER="sudo docker" BOX_CPUS="$(nproc)" BOX_MEMORY=56g
./setup.sh; pawprint/setup.sh
echo "== setup done after $SECONDS s"
mkdir -p ~/results
./box off <<< "JOBS=$(nproc) ${SWEEP_ENV:-} bash /work/pawprint/sweep.sh" > ~/results/pawprint-sweep-x64.txt 2>&1
echo "== sweep done after $SECONDS s"
