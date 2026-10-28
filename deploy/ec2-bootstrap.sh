#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 EC2 instance. Run as the "ubuntu" user: bash deploy/ec2-bootstrap.sh
# Prerequisite: the instance has an IAM instance profile (see docs/RUNBOOK.md) and this repo is cloned at /opt/eventreg.
set -euo pipefail
sudo apt-get update
sudo apt-get install -y ca-certificates curl git jq unattended-upgrades docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
command -v aws > /dev/null || sudo snap install aws-cli --classic
sudo mkdir -p /opt/eventreg/certs /opt/eventreg/deploy/generated
sudo chown -R "$USER":"$USER" /opt/eventreg

cd /opt/eventreg
bash deploy/cloudflare-ips.sh

( crontab -l 2>/dev/null | grep -v eventreg || true
  echo "15 2 * * * /opt/eventreg/deploy/backup/pg_backup.sh >> /var/log/eventreg-backup.log 2>&1  # eventreg"
  echo "30 3 * * 1 /opt/eventreg/deploy/cloudflare-ips.sh --reload >> /var/log/eventreg-cf-ips.log 2>&1  # eventreg"
) | crontab -
sudo touch /var/log/eventreg-backup.log /var/log/eventreg-cf-ips.log
sudo chown "$USER" /var/log/eventreg-backup.log /var/log/eventreg-cf-ips.log

cat <<MSG

Done. Next:
  1. Log out and back in (docker group), or run: newgrp docker
  2. Copy deploy/env.production.example to /opt/eventreg/.env and fill it in (chmod 600 .env).
  3. Put the Cloudflare Origin Certificate in /opt/eventreg/certs/origin.pem and origin.key (chmod 600).
  4. Add the GitHub deploy public key to ~/.ssh/authorized_keys with its forced command (docs/RUNBOOK.md, section 4).
  5. Run the first deploy from GitHub Actions (or: deploy/deploy.sh <full-commit-sha>).
MSG
