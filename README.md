# TaskFlow

TaskFlow is a team collaboration and project management web application built with a **Flask REST API**, **PostgreSQL**, and a **Vanilla HTML/CSS/ES6 JavaScript** frontend. It supports a two-VM production topology (application server + private database server over TLS) as well as single-host Docker Compose and Kubernetes deployment.

---

## Project Structure

```text
taskflow/
├── backend/                 # Flask REST API, SQLAlchemy models, Alembic migrations, pytest suite
│   ├── app/                 # Blueprints: auth, users, teams, projects, tasks, notifications, analytics, activity, common
│   ├── migrations/          # Alembic database migrations
│   ├── tests/               # Unit and integration tests
│   ├── Dockerfile           # Python 3.12 + Gunicorn (non-root, port 5000)
│   └── requirements.txt
├── frontend/                # Vanilla HTML5 + CSS3 + modular ES6 JavaScript SPA
│   ├── css/                 # Tokens, base styles, layout and component styles
│   ├── js/                  # API client, state, icons, charts, components, and pages
│   ├── index.html
│   ├── nginx.spa.conf       # SPA fallback routing and cache headers
│   └── Dockerfile           # Unprivileged Nginx (port 8080)
├── nginx/
│   └── nginx.conf           # Reverse proxy (/api -> backend:5000, / -> frontend:8080)
├── database/
│   ├── init/                # Initial SQL extensions
│   ├── local-dev.compose.yml# Isolated loopback PostgreSQL (127.0.0.1:5433) for pytest
│   └── vm2/                 # Native PostgreSQL hardening and daily backup scripts for VM2
│       └── docker-alt/      # Optional Docker-based PostgreSQL setup for VM2
├── kubernetes/              # Kubernetes manifests (Namespace, ConfigMap, StatefulSet, Deployments, CronJob, Ingress)
├── docker-compose.yml       # VM1 app stack (+ optional local-db profile)
├── Makefile                 # Common shortcuts (up, down, status, logs, test, k8s-scale-4, k8s-expose)
└── .env.example             # Environment variable template
```

---

## Architecture Overview

```text
Browser
   │  HTTP/HTTPS :8000 (or :80/:443)
   ▼
┌───────────────────────────────────────────────────────┐
│  VM1 — App Server (<VM1_IP>)                          │
│  ┌─────────────────────────────────────────────────┐  │
│  │  taskflow-nginx (Reverse Proxy, 2 MB body cap)  │  │
│  │     ├── /api/*  ──▶ taskflow-backend (:5000)    │  │
│  │     └── /*      ──▶ taskflow-frontend (:8080)   │  │
│  └────────────────────────┬────────────────────────┘  │
└───────────────────────────┼───────────────────────────┘
                            │ Private Network + Mandatory TLS (sslmode=require)
                            │ SCRAM-SHA-256 + UFW restricted to <VM1_IP>
                            ▼
┌───────────────────────────────────────────────────────┐
│  VM2 — Database Server (<VM2_IP>)                     │
│  • PostgreSQL bound strictly to 127.0.0.1 & <VM2_IP>  │
│  • Non-TLS connections rejected via pg_hba.conf       │
│  • Daily 02:00 UTC pg_dump backups (14-day retention) │
└───────────────────────────────────────────────────────┘
```

---

## Tech Stack

- **Frontend:** Vanilla HTML5, CSS3, Modular ES6 JavaScript (`nginxinc/nginx-unprivileged:1.27-alpine`, port `8080`)
- **Backend:** Python 3.12, Flask, SQLAlchemy 2, Flask-Migrate (Alembic), Marshmallow / flask-smorest (OpenAPI 3.0 at `/api/docs`), Flask-JWT-Extended (`HS256`), Argon2id, Gunicorn (port `5000`)
- **Database:** PostgreSQL (14 normalized tables, strict `CHECK`/`UNIQUE`/`FK` constraints, immutable audit logs)
- **Infrastructure:** Docker, Docker Compose, Nginx, UFW, OpenSSL TLS, Kubernetes manifests (`kubernetes/`)

---

## Role-Based Access Control (RBAC)

Permissions are enforced on the Flask backend and reflected in the UI:

| Feature | Admin | Project Manager | Member |
| :--- | :---: | :---: | :---: |
| Create Users, Specialties & Manage Workspace Roles | Yes *(self-protected)* | No | No |
| Manage Teams | Yes | Yes | View own teams |
| Create Projects | Yes *(assigns PM)* | Yes | No |
| Manage Project Members & Labels | Assigns PMs | Yes *(adds/removes Members)* | No |
| Create, Assign & Manage Tasks | Read-only + Comment | Yes *(assigns Members)* | Claim unassigned + edit/move own tasks |
| My Tasks Workspace | — | — | Yes *(List & Board)* |
| Analytics (`/analytics`) | Workspace-wide | Managed projects only | Blocked (`403`) |
| Audit Logs | Includes deleted entities | Active project activity | Authorized project activity |

---

## Database Schema (14 Tables)

`users`, `user_preferences`, `teams`, `team_members`, `projects`, `project_members`, `tasks`, `task_comments`, `task_labels`, `task_label_assignments`, `notifications` (with partial unique `dedupe_key`), `activity_logs` (`ON DELETE SET NULL`), `refresh_tokens` (SHA-256 hashed with rotation & reuse detection), and `password_reset_tokens`.

---

## Deployment Models (Four Stages)

### Stage 1: Virtual Machines (Native Installation + Nginx + PostgreSQL on VM2)

#### 1. Database Server (VM2)

Copy `database/vm2/.env.db.example` to `database/vm2/.env`, fill in `VM1_PRIVATE_IP`, `VM2_PRIVATE_IP`, and a strong `POSTGRES_PASSWORD`, then run on VM2:

```bash
sudo bash database/vm2/setup-vm2-native-postgres.sh
```

This installs native PostgreSQL, generates TLS certificates, binds `listen_addresses` strictly to `127.0.0.1,<VM2_PRIVATE_IP>`, configures `pg_hba.conf` (`hostssl ... scram-sha-256` from VM1 only), enables UFW (`22/tcp` + `5432/tcp` from VM1 only), and schedules daily `02:00 UTC` backups in `/srv/taskflow/backups` with 14-day retention.

#### 2. Native Application Server (VM1)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# Export DATABASE_URL pointing to VM2 (?sslmode=require), SECRET_KEY, and JWT_SECRET_KEY
flask db upgrade
gunicorn --bind 127.0.0.1:5000 --workers 2 wsgi:app
```

Configure host Nginx to serve `frontend/` on `/` (with `try_files $uri $uri/ /index.html;`) and proxy `/api/` to `http://127.0.0.1:5000`.

---

### Stage 2: Containers (Docker & Docker Compose with Persistent Volume)

Run the containerized application stack with a persistent Docker volume (`taskflow_pgdata`) on the private `taskflow_internal` bridge network:

```bash
cp .env.example .env
# All-in-one 4-container mode (includes PostgreSQL container with persistent volume):
docker compose --profile local-db up -d --build
docker exec taskflow-backend flask db upgrade
docker exec taskflow-backend flask create-admin --email admin@example.com --name "Workspace Admin" --password "<STRONG_PASS>"

# Or VM1 containers -> VM2 PostgreSQL:
docker compose up -d --build
```

Verify readiness:

```bash
curl -fsS http://localhost:8000/api/health/ready
# {"data":{"database":"ok","status":"ready"}}
```

---

### Stage 3: Kubernetes (Minikube Cluster — Replicas, Scaling & Self-Healing)

All manifests in `kubernetes/` target namespace `taskflow` (`backend:5000`, `frontend:8080`, `gateway` NodePort `30080`, `postgres` StatefulSet + `10Gi` PVC, migration `Job`, hourly deadline `CronJob`, and `Ingress`):

```bash
minikube start
minikube image load taskflow-backend:latest
minikube image load taskflow-frontend:latest
minikube image load nginx:alpine

cp kubernetes/02-secret.example.yaml kubernetes/02-secret.yaml
# Fill kubernetes/02-secret.yaml with secrets

kubectl apply -f kubernetes/00-namespace.yaml
kubectl apply -f kubernetes/01-configmap.yaml
kubectl apply -f kubernetes/02-secret.yaml
kubectl apply -f kubernetes/03-postgres-statefulset.yaml
kubectl rollout status statefulset/taskflow-postgres -n taskflow

kubectl apply -f kubernetes/04-db-migrate-job.yaml
kubectl wait --for=condition=complete job/taskflow-db-migrate -n taskflow --timeout=120s

kubectl apply -f kubernetes/05-backend-deployment.yaml \
              -f kubernetes/06-frontend-deployment.yaml \
              -f kubernetes/07-deadline-cronjob.yaml \
              -f kubernetes/09-gateway-nodeport.yaml
```

**Scaling & Self-Healing Demonstration:**

```bash
# Scale backend from 2 to 4 replicas in one command
kubectl scale deployment/taskflow-backend --replicas=4 -n taskflow

# Demonstrate self-healing (delete any pod and observe automatic replacement)
kubectl delete pod <pod-name> -n taskflow
kubectl get pods -n taskflow -w
```

---

### Stage 4: Hybrid Architecture (VM2 Native PostgreSQL + Docker Images + Kubernetes Cluster)

Combines all three techniques together:
1. **Virtual Machine (Stage 1):** Native PostgreSQL runs privately on **VM2** (`<VM2_IP>:5432`, mandatory TLS + UFW).
2. **Containers (Stage 2):** Backend & frontend run from the built Docker images (`taskflow-backend:latest`, `taskflow-frontend:latest`).
3. **Kubernetes (Stage 3):** The application runs as replicated Deployments on **Minikube** (without `03-postgres-statefulset.yaml`), with `taskflow-secrets` setting `DATABASE_URL` directly to `<VM2_IP>:5432/taskflow?sslmode=require`.

```bash
kubectl apply -f kubernetes/00-namespace.yaml \
              -f kubernetes/05-backend-deployment.yaml \
              -f kubernetes/06-frontend-deployment.yaml \
              -f kubernetes/07-deadline-cronjob.yaml \
              -f kubernetes/09-gateway-nodeport.yaml

# Access via Minikube NodePort or expose to host network on port 8090:
make k8s-expose
```

Deleting application Pods on Kubernetes triggers automatic self-healing while all persistent data remains untouched on VM2.

---

## Measured Comparison (Four Deployment Models)

| Measure | Stage 1: VM | Stage 2: Containers | Stage 3: Kubernetes | Stage 4: Hybrid |
| :--- | :--- | :--- | :--- | :--- |
| **Time to start the service** | ~30–45 s (VM boot) / ~2 s service | ~6 s (`docker compose` ready) | ~20 s cluster + ~23 s rollout | ~23 s rollout (VM2 DB always on) |
| **Disk space used** | ~11 GB (Ubuntu OS + PostgreSQL + 87 MB app) | ~1.16 GB (4 Docker images) | ~3.05 GB (Minikube base + images) | ~11 GB VM2 + ~2.39 GB Minikube/app |
| **Memory used when idle** | ~1.5 GiB VM (~272 MiB Postgres RSS) | ~24 MiB app stack (+ DB) | ~969 MiB Minikube node | ~969 MiB Minikube + ~272 MiB VM2 DB |
| **Behaviour when app stopped** | Down until manually restarted | Auto-restarts (brief ~3–6 s gap) | Zero-downtime self-healing (~17 s) | Zero-downtime (~17 s) + VM2 data intact |
| **Effort to run 4 copies** | High (manual VM/port & LB setup) | Medium (manual compose + proxy) | 1 command (`kubectl scale`, ~14 s) | 1 command (`kubectl scale`, ~14 s) |

---

## Backups & Restore (VM2)

- **Automated daily backup:** `/etc/cron.d/taskflow-db-backup` → `/usr/local/bin/taskflow-db-backup.sh` → `/srv/taskflow/backups/` (14-day retention).
- **Manual backup on VM2:**
  ```bash
  sudo /usr/local/bin/taskflow-db-backup.sh
  ```
- **Restore from dump:**
  ```bash
  sudo runuser -u postgres -- pg_restore -d taskflow --clean --if-exists /srv/taskflow/backups/taskflow_<TIMESTAMP>.dump
  ```

---

## Running Tests

Tests run against an isolated local PostgreSQL container (`127.0.0.1:5433`):

```bash
make test
```

Or manually:

```bash
docker compose -f database/local-dev.compose.yml up -d
cd backend && .venv/bin/pytest -v
```
