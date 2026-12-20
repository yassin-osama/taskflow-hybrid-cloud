#!/usr/bin/env bash
# =============================================================================
# TaskFlow VM2 Automated Native PostgreSQL Backup Script
# Installed at: /usr/local/bin/taskflow-db-backup.sh
# Scheduled via: /etc/cron.d/taskflow-db-backup (daily at 02:00 UTC)
# =============================================================================
set -euo pipefail

ENV_FILE="/etc/taskflow/db.env"
if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
fi

POSTGRES_DB="${POSTGRES_DB:-taskflow}"
BACKUP_DIR="/srv/taskflow/backups"
RETENTION_DAYS=14
TIMESTAMP="$(date -u +%Y-%m-%d_%H%M%S)"
TMP_FILE="${BACKUP_DIR}/${POSTGRES_DB}_${TIMESTAMP}.dump.tmp"
OUT_FILE="${BACKUP_DIR}/${POSTGRES_DB}_${TIMESTAMP}.dump"

mkdir -p "${BACKUP_DIR}"
chown postgres:postgres "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

cleanup() {
  rm -f "${TMP_FILE}"
}
trap cleanup EXIT

runuser -u postgres -- pg_dump -d "${POSTGRES_DB}" -Fc > "${TMP_FILE}"
mv "${TMP_FILE}" "${OUT_FILE}"
chown postgres:postgres "${OUT_FILE}"
chmod 600 "${OUT_FILE}"

find "${BACKUP_DIR}" -type f -name "${POSTGRES_DB}_*.dump" -mtime +"${RETENTION_DAYS}" -delete

echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Backup completed: ${OUT_FILE} ($(du -h "${OUT_FILE}" | cut -f1))"
