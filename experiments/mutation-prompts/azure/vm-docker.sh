# Sourced on the Azure VM: Docker, with the same network rules for containers as on the Mac.
sudo DEBIAN_FRONTEND=noninteractive apt-get -qq update && sudo DEBIAN_FRONTEND=noninteractive apt-get -qq install -y docker.io > /dev/null
# Containers may not reach the VM's network or Azure's metadata services, except for DNS.
for n in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10 168.63.129.16/32; do
  sudo iptables -I DOCKER-USER -d $n -m conntrack --ctstate NEW -j DROP; done
for p in udp tcp; do sudo iptables -I DOCKER-USER -p $p -d 168.63.129.16 --dport 53 -j RETURN; done
