#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT/.env.production}"
BACKUP_FILE="${1:-}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing private environment file: $ENV_FILE" >&2
  exit 2
fi
if [[ -z "$BACKUP_FILE" || ! -f "$BACKUP_FILE" ]]; then
  echo "Usage: CONFIRM_RESTORE=YES bash scripts/restore-postgres.sh backups/backup.dump" >&2
  exit 2
fi
if [[ "${CONFIRM_RESTORE:-}" != "YES" ]]; then
  echo "Restore is destructive. First take a fresh backup, then set CONFIRM_RESTORE=YES." >&2
  exit 3
fi
if [[ -f "$BACKUP_FILE.sha256" ]]; then
  (cd "$(dirname "$BACKUP_FILE")" && sha256sum --check "$(basename "$BACKUP_FILE").sha256")
fi

cd "$ROOT"
docker compose --profile workers --env-file "$ENV_FILE" \
  -f docker-compose.yml \
  -f docker-compose.astra.yml \
  -f docker-compose.edge.yml \
  stop astra-planner astra-engineer astra-reviewer astra-researcher || true

docker compose --env-file "$ENV_FILE" \
  -f docker-compose.yml \
  -f docker-compose.astra.yml \
  -f docker-compose.edge.yml \
  exec -T postgres pg_restore --clean --if-exists --exit-on-error \
    --no-owner --no-privileges -U jassim -d jassim < "$BACKUP_FILE"

echo "Restore completed from: $BACKUP_FILE"
