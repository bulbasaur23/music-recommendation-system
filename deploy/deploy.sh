#!/usr/bin/env bash
# Update Segue on the server to one image tag (Task 11).
#
# GitHub's deploy workflow runs it through an SSH key whose authorized_keys entry forces
# this command, so the key can do nothing else; the tag arrives in SSH_ORIGINAL_COMMAND.
# By hand: `/opt/segue/deploy.sh <40-char commit id | latest>`.
#
# Steps: pull the image -> migrate with the NEW image -> start it -> wait until
# /api/ready says ready -> if it never does, put the previous image back.
# The schema is never downgraded: every migration works with the previous release
# (project rule), so the old image runs fine on the new schema.
set -euo pipefail

SEGUE_DIR="${SEGUE_DIR:-/opt/segue}"
READY_TIMEOUT="${READY_TIMEOUT:-600}" # seconds; CLAP + a big catalog take a while to load

valid_tag() { [[ "$1" =~ ^([0-9a-f]{40}|latest)$ ]]; }

if [[ "${1:-}" == "--check-tag" ]]; then
    if valid_tag "${2:-}"; then exit 0; else exit 2; fi
fi

TAG="${1:-${SSH_ORIGINAL_COMMAND:-}}"
if ! valid_tag "$TAG"; then
    echo "refused: the tag must be a 40-character commit id or 'latest'" >&2
    exit 2
fi

cd "$SEGUE_DIR"
compose() { docker compose --project-directory "$SEGUE_DIR" -f "$SEGUE_DIR/compose.yaml" "$@"; }

previous="$(cat current_tag 2>/dev/null || echo latest)"
echo "deploying $TAG (running: $previous)"

SEGUE_TAG="$TAG" compose pull app
echo "migrating the database with the new image"
SEGUE_TAG="$TAG" compose run --rm --no-deps app alembic upgrade head
SEGUE_TAG="$TAG" compose up -d app caddy

ready() { compose exec -T app curl -fsS -o /dev/null http://127.0.0.1:8000/api/ready; }
deadline=$((SECONDS + READY_TIMEOUT))
until ready 2>/dev/null; do
    if ((SECONDS >= deadline)); then
        echo "not ready after ${READY_TIMEOUT}s; last log lines:" >&2
        compose logs --tail 50 app >&2 || true
        echo "rolling back to $previous" >&2
        SEGUE_TAG="$previous" compose up -d app
        exit 1
    fi
    sleep 5
done

echo "$TAG" > current_tag
docker image prune -f >/dev/null # old images: the disk is 200 GB, the image ~3 GB
echo "deployed $TAG"
