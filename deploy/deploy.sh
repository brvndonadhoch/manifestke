#!/usr/bin/env bash
# Zero-downtime deploy of one release on the EC2 host. Usage: deploy/deploy.sh <tag>
# <tag> is the git commit SHA, which is also the ECR image tag. Rolling back is the same command with an older tag.
#
# Order: pull image -> publish front-end files -> migrate -> start new web replicas next to the old ones ->
# wait until they are healthy -> stop the old ones -> restart worker/beat -> reload nginx -> smoke test.
# If the new replicas never become healthy, they are removed and the old ones keep serving.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:?usage: deploy/deploy.sh <image-tag>}"

# Run the deploy script that belongs to the release being deployed.
if [ -z "${DEPLOY_REEXEC:-}" ]; then
  git fetch --quiet origin
  git checkout --quiet --detach "$TAG"
  exec env DEPLOY_REEXEC=1 ./deploy/deploy.sh "$TAG"
fi

log() { printf '[%s] %s\n' "$(date -u +%FT%TZ)" "$*"; }
envval() { grep -E "^$1=" .env | head -n1 | cut -d= -f2- || true; }

export IMAGE_TAG="$TAG"
COMPOSE=(docker compose -f docker-compose.prod.yml --env-file .env)
APP_IMAGE="$(envval APP_IMAGE)"; REGION="$(envval AWS_REGION)"; REPLICAS="$(envval WEB_REPLICAS)"; REPLICAS="${REPLICAS:-2}"
DOMAIN="$(envval SERVER_NAME)"
PREVIOUS="$(cat .deployed_tag 2>/dev/null || echo none)"
log "Deploying $TAG (currently $PREVIOUS)"

# Fail early, with a clear message, if the host is not fully set up.
[ -s .env ] || { log ".env is missing: copy deploy/env.production.example to .env and fill it in"; exit 1; }
[ -s certs/origin.pem ] && [ -s certs/origin.key ] || { log "certs/origin.pem and certs/origin.key (Cloudflare origin certificate) are missing"; exit 1; }
[ -s deploy/generated/cloudflare_real_ip.conf ] || ./deploy/cloudflare-ips.sh

log "Logging in to ECR and pulling"
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${APP_IMAGE%%/*}" > /dev/null
"${COMPOSE[@]}" pull web

log "Publishing front-end and admin static files"
"${COMPOSE[@]}" run --rm --no-deps -T assets

log "Running database migrations"
"${COMPOSE[@]}" run --rm --no-deps -T migrate

log "Starting infrastructure services if needed"
"${COMPOSE[@]}" up -d --no-deps redis

old_ids="$("${COMPOSE[@]}" ps -q web || true)"
if [ -z "$old_ids" ]; then
  log "First start: bringing up $REPLICAS web replicas"
  "${COMPOSE[@]}" up -d --no-deps --scale web="$REPLICAS" web
else
  log "Starting $REPLICAS new web replicas next to the old ones"
  "${COMPOSE[@]}" up -d --no-deps --no-recreate --scale web=$((REPLICAS * 2)) web
  all_ids="$("${COMPOSE[@]}" ps -q web)"
  new_ids="$(comm -13 <(sort <<<"$old_ids") <(sort <<<"$all_ids"))"
  [ -n "$new_ids" ] || { log "No new containers were created"; exit 1; }

  log "Waiting for the new replicas to become healthy"
  deadline=$((SECONDS + 150))
  while :; do
    pending=0
    for id in $new_ids; do
      state="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$id")"
      [ "$state" = "healthy" ] || pending=1
    done
    [ "$pending" -eq 0 ] && break
    if [ "$SECONDS" -ge "$deadline" ]; then
      log "New replicas did not become healthy. Rolling back to the old ones."
      for id in $new_ids; do docker logs --tail 40 "$id" || true; done
      docker stop -t 5 $new_ids > /dev/null; docker rm $new_ids > /dev/null
      exit 1
    fi
    sleep 3
  done

  log "Stopping the old replicas (in-flight requests finish first)"
  docker stop -t 40 $old_ids > /dev/null
  docker rm $old_ids > /dev/null
fi

log "Restarting worker and beat on the new image"
"${COMPOSE[@]}" up -d --no-deps worker beat

log "Applying nginx configuration"
"${COMPOSE[@]}" up -d --no-deps nginx
"${COMPOSE[@]}" exec -T nginx sh -c '/docker-entrypoint.d/20-envsubst-on-templates.sh && nginx -t && nginx -s reload'

log "Smoke test"
curl -fsSk --retry 10 --retry-delay 3 --max-time 10 --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/readyz" > /dev/null

echo "$PREVIOUS" > .previous_tag
echo "$TAG" > .deployed_tag
docker image prune -f --filter "until=168h" > /dev/null || true
log "Deployed $TAG. To roll back: deploy/deploy.sh $PREVIOUS"
