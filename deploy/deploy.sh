#!/usr/bin/env bash
# Update Segue on the server to one image tag (Task 11).
#
# GitHub's deploy workflow runs it through an SSH key whose authorized_keys entry forces
# this command, so the key can do nothing else; the tag arrives in SSH_ORIGINAL_COMMAND.
# By hand: `/opt/segue/deploy.sh <40-char commit id | latest>`.
#
# Steps: pull the image -> ask the NEW image where the schema stands and migrate only
# if it is behind -> start it -> wait until /api/ready says ready -> if it never does,
# put the previous image back -> remove images older than the previous one.
# The schema is never downgraded: every migration works with the previous release
# (project rule), so the old image runs fine on the new schema.
set -euo pipefail

SEGUE_DIR="${SEGUE_DIR:-/opt/segue}"
READY_TIMEOUT="${READY_TIMEOUT:-600}" # seconds; CLAP + a big catalog take a while to load
READY_POLL="${READY_POLL:-5}"         # seconds between readiness checks
IMAGE="ghcr.io/bulbasaur23/segue"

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
# The new image says where the schema stands. A rollback image doesn't know newer
# revisions ("ahead"): never run its alembic (it can't upgrade to an unknown head and
# must not downgrade). Migrations are backward compatible, so it runs on the newer schema.
state="$(SEGUE_TAG="$TAG" compose run --rm --no-deps -T app python -m app.db.schema_check | tail -n 1)"
case "$state" in
    current) echo "schema already current" ;;
    behind | missing)
        echo "schema $state: migrating with the new image"
        SEGUE_TAG="$TAG" compose run --rm --no-deps -T app alembic upgrade head
        ;;
    ahead) echo "schema ahead of $TAG (a rollback): not migrating" ;;
    *) echo "unexpected schema state: '$state'" >&2; exit 1 ;;
esac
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
    sleep "$READY_POLL"
done

echo "$TAG" > current_tag
# Keep only this image and the previous one (the rollback target): each is ~4 GB and the
# boot disk is 100 GB. `prune -f` alone would keep every tagged image forever.
docker image ls "$IMAGE" --format '{{.Repository}}:{{.Tag}}' | while read -r ref; do
    tag="${ref##*:}"
    [[ "$tag" == "$TAG" || "$tag" == "$previous" || "$tag" == latest ]] && continue
    docker rmi "$ref" >/dev/null || true
done
docker image prune -f >/dev/null
echo "deployed $TAG"
