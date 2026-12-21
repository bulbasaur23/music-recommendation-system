#!/usr/bin/env bash
# Task 11 (Azure): migrate production with the NEW image, before the API switches to it.
# Runs in .github/workflows/deploy.yml, the only place that migrates production.
#
#   MUSICREC_DATABASE_URL=... deploy/migrate.sh ghcr.io/bulbasaur23/segue:<40-hex commit>
#   deploy/migrate.sh --check-image IMAGE      # only says whether IMAGE is acceptable
#
# The image asks the database where it stands (app/db/schema_check.py):
#   current          nothing to do
#   behind, missing  alembic upgrade head (an empty Supabase is "missing")
#   ahead            the database is newer than this image: a rollback; never migrate
#                    (rollback never downgrades: every migration works with the previous release)
# The database URL reaches the container by name (-e MUSICREC_DATABASE_URL), never as a value
# on a command line.
set -euo pipefail

IMAGE_RE='^ghcr\.io/bulbasaur23/segue:[0-9a-f]{40}$'
valid() { [[ "$1" =~ $IMAGE_RE ]]; }

if [[ "${1:-}" == "--check-image" ]]; then
    if valid "${2:-}"; then exit 0; else exit 2; fi
fi

image="${1:-}"
if ! valid "$image"; then
    echo "migrate: refusing image '$image' (expected ghcr.io/bulbasaur23/segue:<commit>)" >&2
    exit 2
fi
if [[ -z "${MUSICREC_DATABASE_URL:-}" ]]; then
    echo "migrate: MUSICREC_DATABASE_URL is not set" >&2
    exit 2
fi

in_image() { docker run --rm -e MUSICREC_DATABASE_URL "$image" "$@"; }

# Logs may come first; the answer is the last line.
state="$(in_image python -m app.db.schema_check | tail -n 1)"
case "$state" in
    current)
        echo "migrate: schema current, nothing to do" ;;
    behind|missing)
        echo "migrate: schema $state, upgrading with $image"
        in_image alembic upgrade head ;;
    ahead)
        echo "migrate: the database is newer than this image (a rollback): not migrating" ;;
    *)
        echo "migrate: unexpected schema state '$state'" >&2
        exit 1 ;;
esac
