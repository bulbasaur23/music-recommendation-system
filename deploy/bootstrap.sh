#!/usr/bin/env bash
# One-time setup of the Oracle server for Segue (Task 11). Run once, as root, from a
# copy of this repo's deploy/ folder:   sudo bash bootstrap.sh
# Safe to run again: every step checks before it changes anything.
#
# It: opens ports 80/443 in the server's own firewall (Oracle's Ubuntu images reject
# everything but SSH), turns on automatic security updates, installs Docker, creates the
# `deploy` user that GitHub logs in as, and puts compose.yaml, Caddyfile and deploy.sh
# in /opt/segue. It never touches secrets: you write /opt/segue/.env yourself.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then echo "run as root: sudo bash $0" >&2; exit 1; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DEBIAN_FRONTEND=noninteractive

echo "== packages and automatic security updates"
apt-get update -q
apt-get install -y -q ca-certificates curl unattended-upgrades iptables-persistent
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'CONF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
CONF

echo "== firewall: allow HTTP and HTTPS (before Oracle's REJECT rule), keep across reboots"
for port in 80 443; do
    if ! iptables -C INPUT -p tcp -m state --state NEW --dport "$port" -j ACCEPT 2>/dev/null; then
        reject_line="$(iptables -L INPUT --line-numbers | awk '/REJECT/ {print $1; exit}')"
        iptables -I INPUT "${reject_line:-1}" -p tcp -m state --state NEW --dport "$port" -j ACCEPT
    fi
done
# Saved BEFORE Docker starts, so Docker's own rules (it rebuilds them) aren't frozen in
if ! systemctl is-active --quiet docker 2>/dev/null; then
    netfilter-persistent save
fi

echo "== Docker (from Docker's own apt repository)"
if ! command -v docker >/dev/null; then
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    codename="$(. /etc/os-release && echo "$VERSION_CODENAME")"
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $codename stable" \
        > /etc/apt/sources.list.d/docker.list
    apt-get update -q
    apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi
systemctl enable --now docker

echo "== the deploy user and /opt/segue"
id deploy >/dev/null 2>&1 || useradd --create-home --shell /bin/bash deploy
usermod -aG docker deploy
install -d -o deploy -g deploy -m 0755 /opt/segue
install -o deploy -g deploy -m 0644 "$HERE/compose.yaml" "$HERE/Caddyfile" /opt/segue/
install -o deploy -g deploy -m 0755 "$HERE/deploy.sh" /opt/segue/
if [[ ! -f /opt/segue/.env ]]; then
    install -o deploy -g deploy -m 0600 "$HERE/env.example" /opt/segue/.env
    echo "   /opt/segue/.env created from env.example: fill it in (it holds the database password)"
fi
install -d -o deploy -g deploy -m 0700 /home/deploy/.ssh
touch /home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys
chmod 600 /home/deploy/.ssh/authorized_keys

cat <<'NEXT'

Done. Next (see deploy/README.md):
 1. Edit /opt/segue/.env (sudo -u deploy nano /opt/segue/.env).
 2. Add the deploy key to /home/deploy/.ssh/authorized_keys as ONE line:
    command="/opt/segue/deploy.sh",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA... segue-deploy
NEXT
