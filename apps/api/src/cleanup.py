"""Periodic TTL expiry worker (in-process)."""
import asyncio
import logging
import os
from typing import Optional
from .storage import PasteStorage
from .cache import PasteCache
from .metrics import metrics

logger = logging.getLogger(__name__)

class CleanupWorker:
    def __init__(self, storage: PasteStorage, cache: PasteCache):
        self.storage = storage
        self.cache = cache
        self.interval = int(os.getenv("CLEANUP_INTERVAL_SEC", 10))
        self.running = False
        self.task: Optional[asyncio.Task] = None
    
    async def start(self):
        """Start the cleanup worker."""
        if self.running:
            return
        
        self.running = True
        self.task = asyncio.create_task(self._run_loop())
        logger.info(f"Cleanup worker started with {self.interval}s interval")
    
    async def stop(self):
        """Stop the cleanup worker."""
        self.running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        logger.info("Cleanup worker stopped")
    
    async def _run_loop(self):
        """Main cleanup loop."""
        while self.running:
            try:
                await self._cleanup_expired()
                await asyncio.sleep(self.interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Cleanup error: {e}")
                metrics.record_cleanup("error")
                await asyncio.sleep(self.interval)
    
    async def _cleanup_expired(self):
        """Clean up expired and deleted pastes."""
        try:
            # Clean up from storage
            deleted_count = await self.storage.cleanup_expired()
            
            if deleted_count > 0:
                logger.info(f"Cleaned up {deleted_count} expired/deleted pastes")
                metrics.record_cleanup("success", deleted_count)
            else:
                metrics.record_cleanup("success")
            
            # Update paste statistics for metrics
            stats = await self.storage.get_stats()
            metrics.update_paste_stats(stats)
            
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
            metrics.record_cleanup("error")
            raise

# Global cleanup worker instance
cleanup_worker: Optional[CleanupWorker] = None

async def start_cleanup_worker(app):
    """Start the cleanup worker when app starts."""
    global cleanup_worker
    
    # Get storage and cache from app
    storage = app.get('storage')
    cache = app.get('cache')
    
    if storage and cache:
        cleanup_worker = CleanupWorker(storage, cache)
        await cleanup_worker.start()
    else:
        logger.error("Cannot start cleanup worker: missing storage or cache")

async def stop_cleanup_worker(app):
    """Stop the cleanup worker when app stops."""
    global cleanup_worker
    
    if cleanup_worker:
        await cleanup_worker.stop()
        cleanup_worker = None
