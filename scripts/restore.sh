#!/usr/bin/env bash
# Restores a backup created by backup.sh. DESTRUCTIVE: overwrites current
# data. Usage: scripts/restore.sh backups/<timestamp>
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "usage: $0 backups/<timestamp>" >&2
  exit 1
fi
IN="$(cd "$1" && pwd)"
COMPOSE="docker compose -f docker/docker-compose.yml"

read -r -p "This overwrites the current Postgres/Neo4j/object store data with the backup at ${IN}. Type 'yes' to continue: " CONFIRM
[ "$CONFIRM" = "yes" ] || { echo "Aborted."; exit 1; }

echo "==> Postgres"
PGUSER="${POSTGRES_USER:-wardline}"
PGDB="${POSTGRES_DB:-wardline}"
# Stop on a missing or unreadable dump before anything is dropped.
$COMPOSE exec -T postgres pg_restore --list < "${IN}/postgres.dump" > /dev/null
# They would reconnect and write while the restore is running.
$COMPOSE stop api worker
# Start from an empty database: pg_restore --clean leaves tables newer than the
# backup in place, which breaks both the restore and the migrations after it.
$COMPOSE exec -T postgres dropdb -U "$PGUSER" --maintenance-db=postgres --if-exists --force "$PGDB"
$COMPOSE exec -T postgres createdb -U "$PGUSER" --maintenance-db=postgres "$PGDB"
$COMPOSE exec -T postgres pg_restore -U "$PGUSER" -d "$PGDB" < "${IN}/postgres.dump"

echo "==> Migrations"
# An older backup brings back the older schema; a current one needs no change.
$COMPOSE run --rm --no-deps migrator

echo "==> Neo4j (requires downtime)"
$COMPOSE stop neo4j
$COMPOSE cp "${IN}/neo4j.dump" neo4j:/data/dumps/neo4j.dump 2>/dev/null || true
$COMPOSE run --rm --entrypoint /bin/bash neo4j -c \
  "mkdir -p /data/dumps && cp /data/dumps/neo4j.dump /tmp/ 2>/dev/null; neo4j-admin database load neo4j --from-path=/data/dumps --overwrite-destination=true"
$COMPOSE start neo4j

echo "==> Object store"
# Backups made before the move to SeaweedFS keep their objects in minio/ (written by mc mirror).
OBJ="${IN}/objects"; [ -d "$OBJ" ] || OBJ="${IN}/minio"
$COMPOSE run --rm --no-deps -v "${OBJ}:/backup:ro" api \
  python -m wardline.cli blob-restore /backup

echo "==> Done. Start api and worker again (stopped for the restore):"
echo "    docker compose -f docker/docker-compose.yml up -d api worker"
