setup:
	pip install -r apps/api/requirements.txt

db-init:
	python db/seed.py

api:
	python apps/api/src/main.py

up:
	docker-compose up --build

kind-up:
	bash infra/scripts/kind-up.sh

helm-install:
	bash infra/scripts/helm-install.sh

test:
	pytest apps/api/tests

load-read:
	k6 run load/k6-read-heavy.js

load-stampede:
	k6 run load/k6-stampede.js

urls:
	@echo "API: http://localhost:8085"
	@echo "Prometheus: http://localhost:9090"
	@echo "Grafana: http://localhost:3000"
	@echo "Loki: http://localhost:3100"
