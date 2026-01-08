# Pastebin Service

A comprehensive, local-first Pastebin service built with Python, aiohttp, and observability in mind.

## Features

- **CRUD Operations**: Create, read, update, and delete pastes via REST API
- **TTL & Expiration**: Configurable time-to-live with automatic cleanup
- **Burn After Read**: One-time read pastes that self-destruct
- **Caching**: Multi-tier caching with Redis + in-process LRU
- **Singleflight**: Concurrent request coalescing to prevent cache stampedes
- **Rate Limiting**: Per-IP token bucket rate limiting
- **Observability**: Prometheus metrics, Grafana dashboards, structured logging
- **Local-first**: Docker Compose for development, optional Kubernetes

## Quick Start

```bash
# Setup environment
make setup && make db-init

# Start all services (API + Redis + Monitoring)
make up

# Start API only (for development)
make api &

# Create a paste
curl -XPOST localhost:8085/v1/pastes \
  -H 'Content-Type: application/json' \
  -d '{"content":"Hello World!","ttl_sec":3600,"title":"greeting"}'

# Read the paste
curl localhost:8085/v1/pastes/<PASTE_ID>

# Run tests
make test

# Run load tests
make load-read
```

## Configuration

Copy `.env.example` to `.env` and customize:

- `WITH_REDIS=true` - Enable Redis for caching and rate limiting
- `ID_KIND=ulid` - ID generation strategy (ulid|random62)
- `MAX_PASTE_BYTES=1048576` - Maximum paste size (1MB)
- `DEFAULT_TTL_SEC=86400` - Default TTL (24 hours)
- `ALLOW_BURN_AFTER_READ=true` - Enable burn-after-read functionality
- `CLEANUP_INTERVAL_SEC=10` - TTL cleanup interval

## API Endpoints

- `POST /v1/pastes` - Create paste
- `GET /v1/pastes/{id}` - Read paste
- `PUT /v1/pastes/{id}` - Update paste (if enabled)
- `DELETE /v1/pastes/{id}` - Delete paste
- `GET /healthz` - Health check
- `GET /readyz` - Readiness check
- `GET /metrics` - Prometheus metrics

## Monitoring

Access the monitoring stack:

- **API**: http://localhost:8085
- **Prometheus**: http://localhost:9090
- **Grafana**: http://localhost:3000 (admin/admin)
- **Loki**: http://localhost:3100

## Load Testing

Three k6 test scenarios:

- `make load-read` - Read-heavy workload (90% reads, 10% creates)
- `k6 run load/k6-mixed.js` - Mixed CRUD operations
- `k6 run load/k6-stampede.js` - Singleflight validation

## Architecture

See [README_DETAILED.md](README_DETAILED.md) for comprehensive design documentation, runbook, and scaling considerations.

## Development

```bash
# Run tests
pytest apps/api/tests/

# Run with hot reload
python apps/api/src/main.py

# Build Docker image
docker build -t pastebin-api apps/api/

# Optional: Kubernetes deployment
make kind-up && make helm-install
```
