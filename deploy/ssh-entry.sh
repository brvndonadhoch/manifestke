#!/usr/bin/env bash
# Forced command for the GitHub deploy key: that key can run exactly one thing, "deploy <40-character commit sha>".
# Installed in ~/.ssh/authorized_keys like this (one line):
#   command="/opt/manifestke/deploy/ssh-entry.sh",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA... github-deploy
set -euo pipefail
cmd="${SSH_ORIGINAL_COMMAND:-}"
if [[ "$cmd" =~ ^deploy\ ([0-9a-f]{40})$ ]]; then
  exec /opt/manifestke/deploy/deploy.sh "${BASH_REMATCH[1]}"
fi
echo "This key may only run: deploy <40-character commit sha>" >&2
exit 2
