#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT/.env.production}"
BACKUP_DIR="${BACKUP_DIR:-$ROOT/backups}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing private environment file: $ENV_FILE" >&2
  exit 2
fi

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output="$BACKUP_DIR/jassim-postgres-$timestamp.dump"

cd "$ROOT"
docker compose --env-file "$ENV_FILE" \
  -f docker-compose.yml \
  -f docker-compose.astra.yml \
  -f docker-compose.edge.yml \
  exec -T postgres pg_dump --format=custom --no-owner --no-privileges -U jassim -d jassim > "$output"

test -s "$output"
chmod 600 "$output"
(cd "$BACKUP_DIR" && sha256sum "$(basename "$output")" > "$(basename "$output").sha256")
chmod 600 "$output.sha256"
echo "PostgreSQL backup created: $output"
echo "Checksum: $output.sha256"
