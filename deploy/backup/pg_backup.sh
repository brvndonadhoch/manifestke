#!/usr/bin/env bash
# Nightly PostgreSQL backup to S3 (works for RDS and for the local-db profile). Run from cron as the deploy user.
# Needs in .env: DATABASE_URL, BACKUP_S3_URI (for example s3://my-bucket/backups). Optional: BACKUP_PING_URL
# (a healthchecks.io-style URL that alerts you when backups stop arriving) and BACKUP_DOCKER_NETWORK.
# RDS also takes automatic snapshots; this gives you a portable, independent copy.
set -euo pipefail
cd "$(dirname "$0")/../.."
envval() { grep -E "^$1=" .env | head -n1 | cut -d= -f2-; }
DATABASE_URL="$(envval DATABASE_URL)"; URI="$(envval BACKUP_S3_URI)"; PING="$(envval BACKUP_PING_URL || true)"
NET="$(envval BACKUP_DOCKER_NETWORK || true)"; NET="${NET:-manifestke_default}"
KEY="$URI/manifestke-$(date -u +%Y%m%dT%H%M%SZ).dump"

docker run --rm --network "$NET" postgres:16-alpine pg_dump --format=custom --no-owner "$DATABASE_URL" \
  | aws s3 cp - "$KEY" --sse AES256

bucket="${URI#s3://}"; bucket="${bucket%%/*}"; prefix="${URI#s3://$bucket}"; prefix="${prefix#/}"
bytes="$(aws s3api head-object --bucket "$bucket" --key "${prefix:+$prefix/}${KEY##*/}" --query ContentLength --output text)"
if [ "$bytes" -lt 2000 ]; then echo "Backup looks empty ($bytes bytes)" >&2; exit 1; fi
echo "Backup written: $KEY ($bytes bytes)"
[ -z "$PING" ] || curl -fsS -m 10 --retry 3 "$PING" > /dev/null
