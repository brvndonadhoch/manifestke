#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 EC2 instance. Run as the "ubuntu" user: bash deploy/ec2-bootstrap.sh
# Prerequisite: the instance has an IAM instance profile (see docs/RUNBOOK.md) and this repo is cloned at /opt/manifestke.
set -euo pipefail
sudo apt-get update
sudo apt-get install -y ca-certificates curl git jq unattended-upgrades docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
command -v aws > /dev/null || sudo snap install aws-cli --classic
sudo mkdir -p /opt/manifestke/certs /opt/manifestke/deploy/generated
sudo chown -R "$USER":"$USER" /opt/manifestke

cd /opt/manifestke
bash deploy/cloudflare-ips.sh

( crontab -l 2>/dev/null | grep -v manifestke || true
  echo "15 2 * * * /opt/manifestke/deploy/backup/pg_backup.sh >> /var/log/manifestke-backup.log 2>&1  # manifestke"
  echo "30 3 * * 1 /opt/manifestke/deploy/cloudflare-ips.sh --reload >> /var/log/manifestke-cf-ips.log 2>&1  # manifestke"
) | crontab -
sudo touch /var/log/manifestke-backup.log /var/log/manifestke-cf-ips.log
sudo chown "$USER" /var/log/manifestke-backup.log /var/log/manifestke-cf-ips.log

cat <<MSG

Done. Next:
  1. Log out and back in (docker group), or run: newgrp docker
  2. Copy deploy/env.production.example to /opt/manifestke/.env and fill it in (chmod 600 .env).
  3. Put the Cloudflare Origin Certificate in /opt/manifestke/certs/origin.pem and origin.key (chmod 600).
  4. Add the GitHub deploy public key to ~/.ssh/authorized_keys with its forced command (docs/RUNBOOK.md, section 4).
  5. Run the first deploy from GitHub Actions (or: deploy/deploy.sh <full-commit-sha>).
MSG
