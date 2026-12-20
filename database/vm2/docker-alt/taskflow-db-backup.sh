#!/usr/bin/env bash
# =============================================================================
# TaskFlow VM2 Automated PostgreSQL Backup Script
# Install on VM2:
#   sudo install -m 700 database/vm2/taskflow-db-backup.sh /usr/local/bin/taskflow-db-backup.sh
# Cron (daily at 02:00 UTC):
#   0 2 * * * /usr/local/bin/taskflow-db-backup.sh >> /var/log/taskflow-backup.log 2>&1
# =============================================================================
set -euo pipefail

BACKUP_DIR="/srv/taskflow/backups"
CONTAINER_NAME="taskflow-db"
RETENTION_DAYS=14
TIMESTAMP="$(date -u +%Y-%m-%d_%H%M%S)"
TMP_FILE="${BACKUP_DIR}/taskflow_${TIMESTAMP}.dump.tmp"
OUT_FILE="${BACKUP_DIR}/taskflow_${TIMESTAMP}.dump"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

cleanup() {
  rm -f "${TMP_FILE}"
}
trap cleanup EXIT

# Single quotes guarantee $POSTGRES_USER and $POSTGRES_DB expand inside the DB container,
# never in the empty host cron environment.
docker exec "${CONTAINER_NAME}" sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "${TMP_FILE}"

mv "${TMP_FILE}" "${OUT_FILE}"
chmod 600 "${OUT_FILE}"

find "${BACKUP_DIR}" -type f -name 'taskflow_*.dump' -mtime +"${RETENTION_DAYS}" -delete

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Backup completed: ${OUT_FILE}"
