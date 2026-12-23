#!/usr/bin/env bash
# =============================================================================
# TaskFlow VM2 — Native PostgreSQL Hardened Setup Script (Ubuntu)
#
# What this script configures on VM2 (cloud-server-02):
#   1. Installs native PostgreSQL, OpenSSL, and UFW
#   2. Generates TLS certificate & private key for VM1 <-> VM2 encryption
#   3. Configures listen_addresses strictly to 127.0.0.1 + VM2_PRIVATE_IP
#   4. Configures pg_hba.conf: hostssl SCRAM-SHA-256 ONLY from VM1_PRIVATE_IP
#   5. Creates the taskflow_app role and taskflow database
#   6. Installs daily 02:00 UTC pg_dump backup script with 14-day retention
#   7. Locks down UFW: allows SSH (22) and 5432 ONLY from VM1_PRIVATE_IP
#
# Usage on VM2:
#   sudo bash ~/taskflow-db/setup-vm2-native-postgres.sh
# =============================================================================
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "ERROR: Please run with sudo: sudo bash $0" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_SOURCE="${SCRIPT_DIR}/.env"

if [[ ! -f "${ENV_SOURCE}" ]]; then
  echo "ERROR: Missing ${ENV_SOURCE}. Copy .env.db.example to .env first." >&2
  exit 1
fi

# shellcheck disable=SC1090
source "${ENV_SOURCE}"

: "${VM1_PRIVATE_IP:?VM1_PRIVATE_IP is required in .env}"
: "${VM2_PRIVATE_IP:?VM2_PRIVATE_IP is required in .env}"
: "${POSTGRES_DB:=taskflow}"
: "${POSTGRES_USER:=taskflow_app}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required in .env}"

echo "==> [1/7] Installing native PostgreSQL, OpenSSL, and UFW..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq postgresql openssl ufw

PG_VER="$(find /etc/postgresql -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort -V | tail -n 1)"
if [[ -z "${PG_VER}" ]]; then
  echo "ERROR: Could not detect installed PostgreSQL version under /etc/postgresql" >&2
  exit 1
fi
PG_CONF_DIR="/etc/postgresql/${PG_VER}/main"
echo "    Detected PostgreSQL ${PG_VER} (${PG_CONF_DIR})"

echo "==> [2/7] Generating TLS certificate for private VM1 <-> VM2 encryption..."
CERT_DIR="${PG_CONF_DIR}/certs"
mkdir -p "${CERT_DIR}"
if [[ ! -f "${CERT_DIR}/server.crt" || ! -f "${CERT_DIR}/server.key" ]]; then
  openssl req -new -x509 -days 825 -nodes \
    -subj "/CN=$(hostname)/O=TaskFlow-DB" \
    -addext "subjectAltName=IP:${VM2_PRIVATE_IP},DNS:$(hostname)" \
    -keyout "${CERT_DIR}/server.key" \
    -out "${CERT_DIR}/server.crt" >/dev/null 2>&1
fi
chown -R postgres:postgres "${CERT_DIR}"
chmod 700 "${CERT_DIR}"
chmod 600 "${CERT_DIR}/server.key"
chmod 644 "${CERT_DIR}/server.crt"

echo "==> [3/7] Writing hardened PostgreSQL configuration (99-taskflow.conf)..."
mkdir -p "${PG_CONF_DIR}/conf.d"
if ! grep -Eq "^[[:space:]]*include_dir[[:space:]]*=[[:space:]]*'conf.d'" "${PG_CONF_DIR}/postgresql.conf"; then
  echo "include_dir = 'conf.d'" >> "${PG_CONF_DIR}/postgresql.conf"
fi
cat > "${PG_CONF_DIR}/conf.d/99-taskflow.conf" <<EOF
# TaskFlow VM2 Hardened Native PostgreSQL Configuration
listen_addresses = '127.0.0.1,${VM2_PRIVATE_IP}'
port = 5432
max_connections = 100

# Mandatory TLS for VM1 <-> VM2 connections
ssl = on
ssl_cert_file = '${CERT_DIR}/server.crt'
ssl_key_file = '${CERT_DIR}/server.key'
ssl_min_protocol_version = 'TLSv1.2'

# Strong password hashing
password_encryption = 'scram-sha-256'

# Memory settings
shared_buffers = '256MB'
effective_cache_size = '512MB'
work_mem = '4MB'
maintenance_work_mem = '64MB'

# UTC + audit logging
timezone = 'UTC'
log_timezone = 'UTC'
log_connections = on
log_disconnections = on
log_min_duration_statement = 1000
EOF
chown postgres:postgres "${PG_CONF_DIR}/conf.d/99-taskflow.conf"
chmod 640 "${PG_CONF_DIR}/conf.d/99-taskflow.conf"

echo "==> [4/7] Writing strict pg_hba.conf (TLS-only from VM1 ${VM1_PRIVATE_IP})..."
if [[ ! -f "${PG_CONF_DIR}/pg_hba.conf.orig" ]]; then
  cp "${PG_CONF_DIR}/pg_hba.conf" "${PG_CONF_DIR}/pg_hba.conf.orig"
fi
cat > "${PG_CONF_DIR}/pg_hba.conf" <<EOF
# TaskFlow VM2 Strict Host-Based Authentication
# Local OS admin access (postgres user via sudo/runuser)
local   all             postgres                                peer
local   all             all                                     scram-sha-256

# Localhost loopback on VM2
host    all             all             127.0.0.1/32            scram-sha-256
host    all             all             ::1/128                 scram-sha-256

# Private TLS-ONLY access from VM1 App Server (${VM1_PRIVATE_IP})
hostssl ${POSTGRES_DB}  ${POSTGRES_USER} ${VM1_PRIVATE_IP}/32   scram-sha-256

# Explicitly reject all other network access (non-TLS and unknown hosts)
host    all             all             0.0.0.0/0               reject
host    all             all             ::/0                    reject
EOF
chown postgres:postgres "${PG_CONF_DIR}/pg_hba.conf"
chmod 640 "${PG_CONF_DIR}/pg_hba.conf"

echo "==> [5/7] Enabling & restarting PostgreSQL, creating role and database..."
# Prevent boot-time bind race when DHCP assigns VM2_PRIVATE_IP after PostgreSQL starts
cat > /etc/sysctl.d/99-taskflow-pg.conf <<'SYSCTL'
net.ipv4.ip_nonlocal_bind = 1
SYSCTL
sysctl --system >/dev/null 2>&1 || true

mkdir -p "/etc/systemd/system/postgresql@${PG_VER}-main.service.d"
cat > "/etc/systemd/system/postgresql@${PG_VER}-main.service.d/wait-network.conf" <<'UNIT'
[Unit]
After=network-online.target
Wants=network-online.target
UNIT
systemctl daemon-reload
systemctl enable postgresql >/dev/null 2>&1
systemctl restart "postgresql@${PG_VER}-main"
systemctl is-active --quiet postgresql

# Persist DB env securely for backup script
mkdir -p /etc/taskflow
chmod 700 /etc/taskflow
cat > /etc/taskflow/db.env <<EOF
POSTGRES_DB=${POSTGRES_DB}
POSTGRES_USER=${POSTGRES_USER}
EOF
chmod 600 /etc/taskflow/db.env

# Escape single quotes in password safely for SQL literal
SQL_PASS="${POSTGRES_PASSWORD//\'/\'\'}"

runuser -u postgres -- psql -v ON_ERROR_STOP=1 <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${POSTGRES_USER}') THEN
    EXECUTE format('CREATE ROLE %I WITH LOGIN PASSWORD %L', '${POSTGRES_USER}', '${SQL_PASS}');
  ELSE
    EXECUTE format('ALTER ROLE %I WITH LOGIN PASSWORD %L', '${POSTGRES_USER}', '${SQL_PASS}');
  END IF;
END
\$\$;
SQL

if ! runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_database WHERE datname = '${POSTGRES_DB}'" | grep -q 1; then
  runuser -u postgres -- psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${POSTGRES_DB}\" OWNER \"${POSTGRES_USER}\" ENCODING 'UTF8';"
fi

runuser -u postgres -- psql -d "${POSTGRES_DB}" -v ON_ERROR_STOP=1 <<SQL
ALTER DATABASE "${POSTGRES_DB}" OWNER TO "${POSTGRES_USER}";
GRANT ALL PRIVILEGES ON DATABASE "${POSTGRES_DB}" TO "${POSTGRES_USER}";
GRANT ALL ON SCHEMA public TO "${POSTGRES_USER}";
DO \$\$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pgcrypto') THEN
    CREATE EXTENSION IF NOT EXISTS pgcrypto;
  END IF;
END
\$\$;
SQL

echo "==> [6/7] Installing automated daily backup script & cron job (14-day retention)..."
install -m 700 "${SCRIPT_DIR}/taskflow-db-backup-native.sh" /usr/local/bin/taskflow-db-backup.sh
cat > /etc/cron.d/taskflow-db-backup <<'CRON'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
0 2 * * * root /usr/local/bin/taskflow-db-backup.sh >> /var/log/taskflow-backup.log 2>&1
CRON
chmod 644 /etc/cron.d/taskflow-db-backup

# Run one immediate backup to prove it works
/usr/local/bin/taskflow-db-backup.sh

echo "==> [7/7] Configuring UFW Firewall (SSH + 5432 strictly from VM1 ${VM1_PRIVATE_IP})..."
ufw allow 22/tcp comment 'SSH' >/dev/null
ufw allow from "${VM1_PRIVATE_IP}" to "${VM2_PRIVATE_IP}" port 5432 proto tcp comment 'TaskFlow VM1 to PostgreSQL' >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw --force enable >/dev/null

echo ""
echo "============================================================================="
echo "  VM2 Native PostgreSQL ${PG_VER} Setup Complete!"
echo "============================================================================="
echo "Listening sockets (5432):"
ss -tlnp | grep 5432 || true
echo ""
echo "UFW rules:"
ufw status numbered
echo ""
echo "Backups in /srv/taskflow/backups:"
ls -lh /srv/taskflow/backups
echo "============================================================================="
