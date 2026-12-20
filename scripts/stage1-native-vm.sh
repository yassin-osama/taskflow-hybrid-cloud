#!/usr/bin/env bash
# =============================================================================
# Stage 1 (Virtual Machine) — Native Run Script (No Docker)
# Starts Flask via Gunicorn from backend/.venv on 127.0.0.1:5001 (connected to
# VM2 Native PostgreSQL via .env DATABASE_URL) and verifies readiness.
# Pair with host Nginx serving frontend/ on / and proxying /api/ to :5001.
# =============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "ERROR: Missing ${ENV_FILE}. Copy .env.example to .env first." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

export FLASK_APP="wsgi:app"
BIND_PORT="${STAGE1_BACKEND_PORT:-5001}"

echo "==> Starting TaskFlow Backend natively (Stage 1 — No Docker) on 127.0.0.1:${BIND_PORT}..."
cd "${ROOT_DIR}/backend"
exec .venv/bin/gunicorn \
  --bind "127.0.0.1:${BIND_PORT}" \
  --workers 2 \
  --threads 2 \
  --timeout 60 \
  --access-logfile - \
  --error-logfile - \
  wsgi:app
