#!/usr/bin/env bash
# A VM for step 0, adapted from ../dst-headroom/azure/vm-dev.sh: a key made for the session, SSH only from this machine's
# public IP, no Azure identity, auto-shutdown as a backstop. Costs money: ask first.
#   azure/vm.sh up      create it (Standard_D16as_v6, about $0.75 an hour, auto-shutdown after HOURS=5)
#   azure/vm.sh sh      run the script on stdin on the VM
#   azure/vm.sh put     copy this folder's scripts to ~/mp on the VM
#   azure/vm.sh down    delete its resource group (only groups with this experiment's name and tag)
# DEV_STATE is a private folder for the session's key.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"; st="${DEV_STATE:?set DEV_STATE to a private folder}"
location=eastus2 size=Standard_D16as_v6 tag=mutation-prompts vm=mutation-prompts user=mp hours="${HOURS:-5}"
remote() { ssh -i "$st/key" -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes -o StrictHostKeyChecking=accept-new \
  -o "UserKnownHostsFile=$st/known_hosts" -o ConnectTimeout=15 -o ServerAliveInterval=30 -o LogLevel=ERROR "$user@$(cat "$st/host")" "$@"; }
case "${1:-}" in
  up)
    [ -z "$(az group list --tag "purpose=$tag" --query '[].name' -o tsv)" ] || { echo "a session group already exists" >&2; exit 2; }
    mkdir -p "$st"; chmod 700 "$st"; ssh-keygen -t ed25519 -N "" -C "$tag" -f "$st/key" -q
    ip="$(curl -fsS --max-time 20 https://api.ipify.org)"; case "$ip" in *[!0-9.]* | "") exit 2 ;; esac
    group="rg-mutation-prompts-$(date -u +%Y%m%d-%H%M%S)"; echo "$group" > "$st/group"
    az group create --name "$group" --location "$location" --tags "purpose=$tag" -o none
    az vm create --resource-group "$group" --name "$vm" --location "$location" --size "$size" \
      --image Canonical:ubuntu-24_04-lts:server:latest --disk-controller-type NVMe --os-disk-size-gb 64 \
      --admin-username "$user" --ssh-key-values "$st/key.pub" --public-ip-sku Standard \
      --nsg "$vm-nsg" --nsg-rule NONE --tags "purpose=$tag" --only-show-errors -o none
    az network nsg rule create --resource-group "$group" --nsg-name "$vm-nsg" --name ssh-from-here --priority 1000 \
      --direction Inbound --access Allow --protocol Tcp --source-address-prefixes "$ip/32" --destination-port-ranges 22 -o none
    end=$(( ($(date +%s) + hours * 3600 + 299) / 300 * 300 ))
    az vm auto-shutdown --resource-group "$group" --name "$vm" --time "$(date -u -r "$end" +%H%M)" -o none
    az vm show -d --resource-group "$group" --name "$vm" --query publicIps -o tsv > "$st/host"
    for i in $(seq 1 40); do remote true 2>/dev/null && break; sleep 10; done
    echo "up: $group, auto-shutdown at $(date -r "$end" +%H:%M)" ;;
  sh) remote 'bash -s' ;;
  put) COPYFILE_DISABLE=1 tar --no-xattrs -C "$root" --exclude results --exclude azure/state -czf - . | remote 'mkdir -p ~/mp && tar -xzf - -C ~/mp' ;;
  down)
    for g in $(az group list --tag "purpose=$tag" --query '[].name' -o tsv); do
      case "$g" in rg-mutation-prompts-*) az group delete --name "$g" --yes -o none ;; *) echo "not mine: $g" >&2; exit 1 ;; esac; done
    left="$(az group list --tag "purpose=$tag" --query '[].name' -o tsv)"; [ -z "$left" ] || { echo "STILL THERE: $left" >&2; exit 1; }
    echo "the VM is gone"; rm -rf "$st" ;;
  *) sed -n 2,9p "$0"; exit 2 ;;
esac
