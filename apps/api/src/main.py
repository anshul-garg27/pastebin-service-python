"""Pastebin aiohttp app bootstrap."""
import asyncio
import os
import logging
import redis.asyncio as redis
from aiohttp import web

from .handlers import setup_routes, setup_components
from .metrics import setup_metrics
from .cleanup import start_cleanup_worker, stop_cleanup_worker
from .logging_json import setup_logging
from .storage import PasteStorage
from .cache import PasteCache
from .ratelimit import RateLimiter
from .utils import parse_bool

logger = logging.getLogger(__name__)

async def init_redis() -> redis.Redis:
    """Initialize Redis connection if enabled."""
    if not parse_bool(os.getenv("WITH_REDIS", "true")):
        return None
    
    try:
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        client = redis.from_url(redis_url, decode_responses=True)
        
        # Test connection
        await client.ping()
        logger.info("Redis connected successfully")
        return client
        
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}, continuing without Redis")
        return None

async def create_app():
    """Create and configure the aiohttp application."""
    app = web.Application()
    
    # Setup logging first
    setup_logging(app)
    
    # Initialize components
    redis_client = await init_redis()
    
    storage = PasteStorage()
    await storage.init_db()
    
    cache = PasteCache(redis_client)
    rate_limiter = RateLimiter(redis_client)
    
    # Setup routes and middleware
    setup_routes(app)
    setup_metrics(app)
    setup_components(app, storage, cache, rate_limiter)
    
    # Setup startup/cleanup
    app.on_startup.append(start_cleanup_worker)
    app.on_cleanup.append(stop_cleanup_worker)
    
    logger.info("Pastebin API application created")
    return app

async def run_app():
    """Run the application."""
    app = await create_app()
    port = int(os.getenv("API_PORT", 8085))
    host = os.getenv("API_HOST", "0.0.0.0")
    
    runner = web.AppRunner(app)
    await runner.setup()
    
    site = web.TCPSite(runner, host, port)
    await site.start()
    
    logger.info(f"Pastebin API started on {host}:{port}")
    
    try:
        # Keep running
        await asyncio.Future()  # Run forever
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    finally:
        await runner.cleanup()

if __name__ == "__main__":
    asyncio.run(run_app())
