#!/usr/bin/env bash
# Makes security group <sg-id> accept HTTPS (443) only from Cloudflare. Run cloudflare-ips.sh first.
# Rules it manages carry the description "cloudflare"; other rules are never touched.
# Usage: deploy/sync-security-group.sh sg-0123456789abcdef0 [--dry-run]
set -euo pipefail
SG="${1:?usage: sync-security-group.sh <security-group-id> [--dry-run]}"
DRY="${2:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
WANT="$HERE/generated/cloudflare_cidrs.txt"
[ -s "$WANT" ] || { echo "Run deploy/cloudflare-ips.sh first." >&2; exit 1; }

have="$(mktemp)"; trap 'rm -f "$have"' EXIT
{
  aws ec2 describe-security-groups --group-ids "$SG" --output text \
    --query "SecurityGroups[0].IpPermissions[?FromPort==\`443\`].IpRanges[?Description=='cloudflare'].CidrIp[]" | tr '\t' '\n'
  aws ec2 describe-security-groups --group-ids "$SG" --output text \
    --query "SecurityGroups[0].IpPermissions[?FromPort==\`443\`].Ipv6Ranges[?Description=='cloudflare'].CidrIpv6[]" | tr '\t' '\n'
} | grep -E '/' | sort -u > "$have" || true

perm() { # perm <cidr>
  if [[ "$1" == *:* ]]; then echo "IpProtocol=tcp,FromPort=443,ToPort=443,Ipv6Ranges=[{CidrIpv6=$1,Description=cloudflare}]"
  else echo "IpProtocol=tcp,FromPort=443,ToPort=443,IpRanges=[{CidrIp=$1,Description=cloudflare}]"; fi
}

for c in $(comm -13 "$have" "$WANT"); do
  echo "add    $c"
  [ "$DRY" = "--dry-run" ] || aws ec2 authorize-security-group-ingress --group-id "$SG" --ip-permissions "$(perm "$c")" > /dev/null
done
for c in $(comm -23 "$have" "$WANT"); do
  echo "remove $c"
  [ "$DRY" = "--dry-run" ] || aws ec2 revoke-security-group-ingress --group-id "$SG" --ip-permissions "$(perm "$c")" > /dev/null
done
echo "Done${DRY:+ (dry run)}."
