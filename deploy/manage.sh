#!/usr/bin/env bash
# Run a Django management command in the deployed image. Example: deploy/manage.sh createsuperuser
set -euo pipefail
cd "$(dirname "$0")/.."
export IMAGE_TAG="$(cat .deployed_tag)"
exec docker compose -f docker-compose.prod.yml --env-file .env run --rm --no-deps web python manage.py "$@"
