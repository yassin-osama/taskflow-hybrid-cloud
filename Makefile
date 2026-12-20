.PHONY: up down restart logs status test check-deadlines k8s-status k8s-scale-4 k8s-scale-2 k8s-expose

# Start VM1 application stack (Docker Compose)
up:
	docker compose up -d --build

# Stop VM1 application stack
down:
	docker compose down

# Restart backend & frontend without rebuild
restart:
	docker compose restart backend frontend nginx

# Tail live logs from backend & nginx
logs:
	docker compose logs -f --tail=50 backend nginx

# Check VM1 containers and live database readiness
status:
	docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}' | grep -E 'NAMES|taskflow'
	@echo ""
	@curl -fsS http://127.0.0.1:8000/api/health/ready && echo ""

# Kubernetes (Minikube) status, scaling, and port-forward shortcuts
k8s-status:
	kubectl get pods,svc,deployments -n taskflow -o wide

k8s-scale-4:
	kubectl scale deployment/taskflow-backend --replicas=4 -n taskflow
	kubectl rollout status deployment/taskflow-backend -n taskflow

k8s-scale-2:
	kubectl scale deployment/taskflow-backend --replicas=2 -n taskflow
	kubectl rollout status deployment/taskflow-backend -n taskflow

# Expose Hybrid Kubernetes Gateway on VM1 port 8090 for host browser access
k8s-expose:
	kubectl port-forward --address 0.0.0.0 svc/taskflow-gateway 8090:80 -n taskflow

# Run full automated backend test suite against isolated local test DB
test:
	docker compose -f database/local-dev.compose.yml up -d
	cd backend && .venv/bin/pytest -v
	docker compose -f database/local-dev.compose.yml stop

# Trigger upcoming-deadline notifications check
check-deadlines:
	docker exec taskflow-backend flask check-deadlines
