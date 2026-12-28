#!/usr/bin/env bash
# Runs the PawPrint sweep on an on-demand Azure VM and deletes the VM afterwards.
# Modeled on instar's scripts/vm-run.sh. Creates one resource group of its own (rg-dst-headroom-<time>, tagged
# purpose=dst-headroom) with one VM: a key pair made for this session, SSH only from this machine's public IP, no
# Azure identity, and Azure's auto-shutdown as a backstop.
# Usage: azure/vm-run.sh --yes      (HOURS=3 sets the auto-shutdown, SWEEP_ENV="N=100 NP=50" a smaller sweep)
#        azure/vm-run.sh --cleanup  deletes groups that earlier sessions left behind
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
location=eastus2 size=Standard_D16as_v6 tag=dst-headroom vm=dst-headroom user=dst hours="${HOURS:-3}"
work="$(mktemp -d)"; group=""; finished=0

delete_group() { # only groups this script made
  [ "$(az group exists --name "$1" -o tsv)" = true ] || return 0
  case "$1" in rg-dst-headroom-*) ;; *) return 1 ;; esac
  [ "$(az group show --name "$1" --query tags.purpose -o tsv)" = "$tag" ] || return 1
  echo "== deleting resource group $1"
  az group delete --name "$1" --yes -o none && [ "$(az group exists --name "$1" -o tsv)" = false ]
}
finish() {
  trap '' INT TERM HUP; trap - EXIT
  if [ -n "$group" ]; then
    if delete_group "$group"; then echo "The VM is gone: $group no longer exists."
    else echo "ERROR: $group may still exist. Run: az group delete --name $group --yes" >&2; finished=0; fi
  fi
  rm -rf "$work"; [ "$finished" = 1 ] && exit 0 || exit 1
}
trap finish EXIT; trap 'exit 130' INT TERM HUP

left="$(az group list --tag "purpose=$tag" --query '[].name' -o tsv)"
if [ "${1:-}" = --cleanup ]; then for g in $left; do delete_group "$g"; done; finished=1; exit; fi
[ "${1:-}" = --yes ] || { echo "Creates $size in $location (about \$0.75 an hour, shut down after $hours h). Pass --yes to go ahead." >&2; exit 2; }
[ -z "$left" ] || { echo "left over: $left. Run azure/vm-run.sh --cleanup" >&2; exit 2; }

stamp="$(date -u +%Y%m%d-%H%M%S)"; out="$root/results/azure-$stamp"; mkdir -p "$out"
ssh-keygen -t ed25519 -N "" -C "$tag" -f "$work/key" -q
ip="$(curl -fsS --max-time 20 https://api.ipify.org)"
case "$ip" in *[!0-9.]* | "") echo "unexpected public IP" >&2; exit 2 ;; esac

group="rg-dst-headroom-$stamp"; echo "== creating $group"
az group create --name "$group" --location "$location" --tags "purpose=$tag" -o none
az vm create --resource-group "$group" --name "$vm" --location "$location" --size "$size" \
  --image Canonical:ubuntu-24_04-lts:server:latest --disk-controller-type NVMe --os-disk-size-gb 64 \
  --admin-username "$user" --ssh-key-values "$work/key.pub" --public-ip-sku Standard \
  --nsg "$vm-nsg" --nsg-rule NONE --tags "purpose=$tag" --only-show-errors -o none
az network nsg rule create --resource-group "$group" --nsg-name "$vm-nsg" --name ssh-from-here --priority 1000 \
  --direction Inbound --access Allow --protocol Tcp --source-address-prefixes "$ip/32" --destination-port-ranges 22 -o none
end=$(( ($(date +%s) + hours * 3600 + 299) / 300 * 300 ))
az vm auto-shutdown --resource-group "$group" --name "$vm" --time "$(date -u -r "$end" +%H%M)" -o none
host="$(az vm show -d --resource-group "$group" --name "$vm" --query publicIps -o tsv)"
echo "== VM is up; auto-shutdown at $(date -r "$end" +%H:%M) local time"

remote() { ssh -i "$work/key" -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes -o StrictHostKeyChecking=accept-new \
  -o "UserKnownHostsFile=$work/known_hosts" -o ConnectTimeout=15 -o ServerAliveInterval=30 -o LogLevel=ERROR "$user@$host" "$@"; }
for i in $(seq 1 40); do remote true 2>/dev/null && break; [ "$i" -lt 40 ] || { echo "no SSH" >&2; exit 1; }; sleep 15; done
COPYFILE_DISABLE=1 tar --no-xattrs -C "$root" -czf - Dockerfile box setup.sh lib.sh check.sh setup9.sh check9.sh own9.sh harness pawprint azure |
  remote 'mkdir -p ~/dst && tar -xzf - -C ~/dst'
remote "SWEEP_ENV='${SWEEP_ENV:-}' setsid nohup bash ~/dst/azure/vm-session.sh > ~/session.log 2>&1 < /dev/null &"
echo "== session started"

fetch() { remote 'tar -czf - -C ~ session.log $(cd ~ && ls -d results 2>/dev/null)' | tar -xzf - -C "$out"; }
lost=0
while :; do
  sleep 60
  if state="$(remote 'cat ~/session.done 2>/dev/null || echo running')"; then lost=0; else lost=$((lost + 1)); state=running; fi
  [ $((SECONDS / 60 % 5)) != 0 ] || fetch 2>/dev/null || true   # a partial copy every few minutes
  [ "$state" = running ] || break
  [ "$lost" -lt 15 ] || { echo "ERROR: lost the VM for 15 minutes" >&2; break; }
  [ "$(date +%s)" -lt $((end - 600)) ] || { echo "ERROR: out of time, copying what there is" >&2; break; }
done
echo "== session ended with: $state"
fetch && echo "== results in $out"
[ "$state" = 0 ] && finished=1
