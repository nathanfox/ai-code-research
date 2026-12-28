#!/bin/bash
# Creates the isolated VM, image and work volume, clones the projects at fixed
# commits and restores packages. Only this script uses the network.
set -euo pipefail
cd "$(dirname "$0")"
export COPYFILE_DISABLE=1
dk() { ${DST_DOCKER:-docker --context colima-dst} "$@"; }
vol="${DST_VOLUME:-dstwork}"

if [ -z "${DST_DOCKER:-}" ]; then # on the Azure VM, vm-session.sh does this part
# A separate VM. Listing one folder replaces Colima's default, the home folder. Trial workspaces go there (trials/).
if ! colima status -p dst >/dev/null 2>&1; then
  mkdir -p -m 700 /Users/Shared/workspaces
  colima start --profile dst --cpus 4 --memory 8 --disk 40 --mount /Users/Shared/workspaces:w \
    --activate=false --ssh-config=false --template=false
  # A changed mount is read-only until the second start.
  colima ssh -p dst -- test -w /Users/Shared/workspaces 2>/dev/null || { colima stop -p dst; colima start -p dst --activate=false --ssh-config=false --template=false; }
fi
if colima ssh -p dst -- test -e "$PWD/setup.sh" 2>/dev/null; then echo "the VM can see this repository; stopping" >&2; exit 1; fi

# Containers may reach the internet, but not the Mac or the local network. Lost when the VM restarts.
colima ssh -p dst -- sudo sh -c 'for n in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10; do
  iptables -C DOCKER-USER -d $n -m conntrack --ctstate NEW -j DROP 2>/dev/null || iptables -I DOCKER-USER -d $n -m conntrack --ctstate NEW -j DROP; done' 2>/dev/null
fi

dk network inspect fetch >/dev/null 2>&1 || dk network create fetch >/dev/null
dk build -q -t dst-sdk - < Dockerfile >/dev/null
dk volume create "$vol" >/dev/null
dk run --rm --network none -v "$vol:/work" dst-sdk bash -c 'mkdir -p /work/home && chown 1000:1000 /work /work/home'
tar --no-xattrs -cf - harness lib.sh check.sh | dk run --rm -i --network none --user 1000:1000 --cap-drop ALL -v "$vol:/work" dst-sdk \
  bash -c 'rm -rf /work/h /work/harness; tar --no-same-owner -C /work -xf - && mv /work/harness /work/h'

./box fetch <<'IN'
set -euo pipefail
get() { # folder repo old-commit fix-commit
  for k in "old $3" "fix $4"; do d=/work/$1/${k%% *}; [ -d "$d/.git" ] && continue
    mkdir -p "$d"; git init -q "$d"; git -C "$d" fetch -q --depth 1 "https://github.com/$2" "${k##* }"; git -C "$d" checkout -q FETCH_HEAD; done; }
get polly App-vNext/Polly       e85e8919f6c63ab02aa343039a0e0ff153173dac f12ab7bf765122f3e4be0e85c57f251b6cc64ee4
get ext   dotnet/extensions     9eefbcf86df73ba2d9774c16e616b3a3bf89c669 9cf661f43c7fb29af22b06b81ff1c049b4bf5dc3
get memo  timonkrebs/MemoizR    3b2be532ba3ddc34eed5391922116a8d4a6df3b1 ee8bdf5e8106658f87fefa47854212a7b9b3f70c
mkdir -p /work/memo/old/packages/coyote  # its nuget.config names this local feed
[ -x /work/tools/coyote ] || dotnet tool install Microsoft.Coyote.CLI --version 1.8.0 --tool-path /work/tools
for v in old fix; do for p in polly ftp memo; do
  cfg=(); [ $p = polly ] && cfg=(--configfile /work/h/polly/restore.config)
  dotnet restore /work/h/$p "${cfg[@]}" -p:Variant=$v -p:HarnessTfm=net10.0 -p:NuGetAudit=false -v q; done; done
IN
echo "ready: run ./box off <<<'bash /work/check.sh'"
