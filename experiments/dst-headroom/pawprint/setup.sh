#!/bin/bash
# Clones PawPrint at a fixed commit, then builds it, the guest programs and the runner. Run ../setup.sh first.
set -euo pipefail
cd "$(dirname "$0")/.."
export COPYFILE_DISABLE=1
tar --no-xattrs -cf - pawprint | ./box off-tar
./box fetch <<'IN'
set -euo pipefail
mkdir -p /work/paw; cd /work/paw
if [ ! -d .git ]; then # full history: its version stamp needs it
  git init -q .; git fetch -q https://github.com/WoofWare/WoofWare.PawPrint ab8959229d06c5378e711598ff6d9a0da227207f; git checkout -q FETCH_HEAD; fi
cd /work; dotnet restore pawprint/runner -v q -p:NuGetAudit=false
for v in old fix; do for g in polly ftp memo; do
  cfg=(); [ $g = polly ] && cfg=(--configfile pawprint/guests/polly/restore.config)
  dotnet restore pawprint/guests/$g "${cfg[@]}" -p:Variant=$v -p:NuGetAudit=false -v q; done; done
IN
./box off <<'IN'
set -euo pipefail
cd /work
for v in old fix; do for g in polly ftp memo; do dotnet build pawprint/guests/$g --no-restore -c Release -p:Variant=$v -v q -clp:ErrorsOnly; done; done
dotnet build pawprint/runner --no-restore -c Release -v q -clp:ErrorsOnly
IN
