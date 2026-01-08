"""Prometheus metrics for the Pastebin service."""
import time
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest
from prometheus_client.exposition import CONTENT_TYPE_LATEST
import logging

logger = logging.getLogger(__name__)

# Create a registry for this app
registry = CollectorRegistry()

# Request metrics
pb_requests_total = Counter(
    'pb_requests_total',
    'Total number of HTTP requests',
    ['route', 'method', 'status'],
    registry=registry
)

pb_request_duration_seconds = Histogram(
    'pb_request_duration_seconds',
    'HTTP request duration in seconds',
    ['route'],
    registry=registry
)

# Paste metrics
pb_pastes_total = Gauge(
    'pb_pastes_total',
    'Total number of pastes by state',
    ['state'],
    registry=registry
)

pb_content_bytes_total = Counter(
    'pb_content_bytes_total',
    'Total bytes of content written',
    registry=registry
)

pb_avg_paste_bytes = Gauge(
    'pb_avg_paste_bytes',
    'Average paste size in bytes',
    registry=registry
)

# Cache metrics
pb_cache_events_total = Counter(
    'pb_cache_events_total',
    'Total cache events',
    ['event'],
    registry=registry
)

pb_singleflight_groups_open = Gauge(
    'pb_singleflight_groups_open',
    'Number of open singleflight groups',
    registry=registry
)

pb_waiters_total = Counter(
    'pb_waiters_total',
    'Total number of waiters in singleflight groups',
    registry=registry
)

# Cleanup metrics
pb_cleanup_runs_total = Counter(
    'pb_cleanup_runs_total',
    'Total cleanup runs',
    ['result'],
    registry=registry
)

pb_cleanup_deleted_total = Counter(
    'pb_cleanup_deleted_total',
    'Total pastes deleted by cleanup',
    registry=registry
)

# Rate limit metrics
pb_ratelimit_blocks_total = Counter(
    'pb_ratelimit_blocks_total',
    'Total rate limit blocks',
    ['kind'],
    registry=registry
)

class MetricsCollector:
    def __init__(self):
        self.total_content_bytes = 0
        self.total_pastes_created = 0
    
    def record_request(self, route: str, method: str, status: int, duration: float):
        """Record HTTP request metrics."""
        pb_requests_total.labels(route=route, method=method, status=str(status)).inc()
        pb_request_duration_seconds.labels(route=route).observe(duration)
    
    def record_paste_created(self, content_size: int):
        """Record paste creation metrics."""
        self.total_content_bytes += content_size
        self.total_pastes_created += 1
        
        pb_content_bytes_total.inc(content_size)
        
        # Update average
        if self.total_pastes_created > 0:
            avg_size = self.total_content_bytes / self.total_pastes_created
            pb_avg_paste_bytes.set(avg_size)
    
    def update_paste_stats(self, stats: dict):
        """Update paste statistics."""
        for state, count in stats.items():
            pb_pastes_total.labels(state=state).set(count)
    
    def record_cache_event(self, event: str, count: int = 1):
        """Record cache events."""
        pb_cache_events_total.labels(event=event).inc(count)
    
    def update_singleflight_stats(self, groups_open: int):
        """Update singleflight metrics."""
        pb_singleflight_groups_open.set(groups_open)
    
    def record_cleanup(self, result: str, deleted_count: int = 0):
        """Record cleanup metrics."""
        pb_cleanup_runs_total.labels(result=result).inc()
        if deleted_count > 0:
            pb_cleanup_deleted_total.inc(deleted_count)
    
    def record_rate_limit_block(self, kind: str):
        """Record rate limit blocks."""
        pb_ratelimit_blocks_total.labels(kind=kind).inc()

# Global metrics collector instance
metrics = MetricsCollector()

def setup_metrics(app):
    """Setup metrics endpoint for the aiohttp app."""
    from aiohttp import web
    
    async def metrics_handler(request):
        """Serve Prometheus metrics."""
        data = generate_latest(registry)
        return web.Response(body=data, content_type=CONTENT_TYPE_LATEST)
    
    app.router.add_get('/metrics', metrics_handler)
    logger.info("Metrics endpoint configured at /metrics")
