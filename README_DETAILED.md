# Pastebin Service — Detailed Design & Runbook

## CRUD Flow
- Create, Read, Update, Delete via RESTful APIs.
- ID: ULID (default, sortable) or base62 (random62) for debugging and uniqueness.
- TTL: Each paste has a TTL; expires at `expires_at`.
- Burn-after-read: Paste is deleted after first read if enabled.

## TTL Semantics & Cleanup
- TTL is enforced at read and by a periodic cleanup worker.
- Cleanup worker runs every `CLEANUP_INTERVAL_SEC`.
- Soft delete by default; hard delete (VACUUM) is demo-only and expensive.

## Caching & Stampede Avoidance
- Read path: cache (Redis/in-proc LRU) → DB.
- Singleflight: concurrent cache misses for same ID collapse to one DB fetch.
- Negative cache for 404s.

## DB Modeling
- SQLite with indices on `expires_at`, `deleted`, `burn_after_read`.
- Simple queries for CRUD and cleanup.

## Abuse Controls
- Size caps (`MAX_PASTE_BYTES`), TTL caps, per-IP rate limits.

## Observability
- Prometheus metrics for requests, cache, cleanup, rate limits, content size.
- Grafana dashboards for RPS, latency, cache hit%, cleanup, rate-limit blocks.
- Loki for structured logs.

## Failure Modes & Runbook
- Redis down: fallback to DB, degraded cache/rate-limit.
- SQLite busy: retry with backoff.
- Worker crash: resumes on next tick.
- Stampede: singleflight ensures one DB read per burst.

## Prototype Knobs
- TTL, cache TTL, cleanup interval, update/burn-after-read toggles.

## Scale Roadmap
- Blob store for content, FTS/search, quotas, sharding, CDN, signed reads.
