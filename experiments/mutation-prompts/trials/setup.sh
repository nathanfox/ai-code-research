#!/bin/bash
# Everything the trials need on this Mac, once. Uses the network for the image, the libraries and their packages. No agents.
# Needs step 0's data in ~/.cache/trial-tools/mutation-prompts/step0/<library>/ (qualify.json, chosen.json, ws.json, mutants.json and the
# mutation report), and the VM from ../dst-headroom/setup.sh. Agents can read neither.
set -euo pipefail
cd "$(dirname "$0")/.."; export COPYFILE_DISABLE=1; data="$HOME/.cache/trial-tools/mutation-prompts"
colima status -p dst >/dev/null 2>&1 || colima start -p dst --activate=false --ssh-config=false --template=false
# Containers may reach the internet, but not the Mac or the local network. Lost when the VM restarts.
(cd / && colima ssh -p dst -- sudo sh -c 'for n in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10; do
  iptables -C DOCKER-USER -d $n -m conntrack --ctstate NEW -j DROP 2>/dev/null || iptables -I DOCKER-USER -d $n -m conntrack --ctstate NEW -j DROP; done')
dk() { docker --context colima-dst "$@"; }
dk network inspect fetch >/dev/null 2>&1 || dk network create fetch >/dev/null
dk image inspect mp-node >/dev/null 2>&1 || { dk pull -q node:24-bookworm; dk tag node:24-bookworm mp-node; }
dk volume create mpwork >/dev/null
dk run --rm --network none -v mpwork:/mp:nocopy mp-node chown 1000:1000 /mp
box() { net=$1; shift; dk run --rm -i --init --network "$net" --user 1000:1000 --cap-drop ALL --security-opt no-new-privileges --cpus 4 --memory 6g \
  --pids-limit 1024 -v mpwork:/mp:nocopy -w /mp -e HOME=/tmp -e TZ=UTC -e CI=1 mp-node "$@"; }
tar --no-xattrs --exclude results --exclude trials --exclude azure --exclude __pycache__ -cf - . | box none tar --no-same-owner -xf - -C /mp
box fetch bash setup.sh
tar --no-xattrs -C "$data/step0" -cf - cron-parser immer marked | box none tar --no-same-owner -xf - -C /mp/work
for l in cron-parser immer marked; do box none python3 compose.py $l ws; done
python3 trials/scope.py --write | tail -7
python3 trials/workspace.py templates
