"""In-process LRU cache + optional Redis + singleflight coalescing."""
import asyncio
import json
import logging
import os
import time
from typing import Optional, Dict, Any, Set, Callable, Awaitable
from collections import OrderedDict
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Singleflight implementation
@dataclass
class FlightGroup:
    future: asyncio.Future
    waiters: int = 0

class SingleFlight:
    def __init__(self):
        self._groups: Dict[str, FlightGroup] = {}
        self._lock = asyncio.Lock()
    
    async def do(self, key: str, fn: Callable[[], Awaitable[Any]]) -> Any:
        """Execute fn only once for concurrent calls with the same key."""
        async with self._lock:
            if key in self._groups:
                group = self._groups[key]
                group.waiters += 1
            else:
                future = asyncio.create_task(fn())
                group = FlightGroup(future=future, waiters=1)
                self._groups[key] = group
        
        try:
            result = await group.future
            return result
        finally:
            async with self._lock:
                group.waiters -= 1
                if group.waiters == 0 and key in self._groups:
                    del self._groups[key]

# In-process LRU cache
class LRUCache:
    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self._cache: OrderedDict = OrderedDict()
        self._lock = asyncio.Lock()
    
    async def get(self, key: str) -> Optional[Any]:
        async with self._lock:
            if key in self._cache:
                # Move to end (most recently used)
                value = self._cache.pop(key)
                self._cache[key] = value
                return value
            return None
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None):
        async with self._lock:
            # Add expiration if TTL specified
            if ttl:
                value = {
                    'data': value,
                    'expires_at': time.time() + ttl
                }
            
            self._cache[key] = value
            
            # Remove oldest if over capacity
            if len(self._cache) > self.max_size:
                self._cache.popitem(last=False)
    
    async def delete(self, key: str):
        async with self._lock:
            self._cache.pop(key, None)
    
    async def clear(self):
        async with self._lock:
            self._cache.clear()
    
    def _is_expired(self, value: Any) -> bool:
        if isinstance(value, dict) and 'expires_at' in value:
            return time.time() > value['expires_at']
        return False

# Redis cache (optional)
class RedisCache:
    def __init__(self, redis_client=None):
        self.redis = redis_client
        self.enabled = redis_client is not None
    
    async def get(self, key: str) -> Optional[Any]:
        if not self.enabled:
            return None
        
        try:
            value = await self.redis.get(key)
            if value:
                return json.loads(value)
        except Exception as e:
            logger.warning(f"Redis get error: {e}")
        return None
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None):
        if not self.enabled:
            return
        
        try:
            serialized = json.dumps(value)
            if ttl:
                await self.redis.setex(key, ttl, serialized)
            else:
                await self.redis.set(key, serialized)
        except Exception as e:
            logger.warning(f"Redis set error: {e}")
    
    async def delete(self, key: str):
        if not self.enabled:
            return
        
        try:
            await self.redis.delete(key)
        except Exception as e:
            logger.warning(f"Redis delete error: {e}")

# Main cache interface
class PasteCache:
    def __init__(self, redis_client=None):
        self.lru = LRUCache(max_size=1000)
        self.redis = RedisCache(redis_client)
        self.singleflight = SingleFlight()
        self.cache_ttl = int(os.getenv("CACHE_TTL_SEC", 60))
        self.negative_ttl = int(os.getenv("NEGATIVE_TTL_SEC", 15))
        self.coalesce_reads = os.getenv("COALESCE_READS", "true").lower() == "true"
        
        # Metrics
        self.hit_count = 0
        self.miss_count = 0
        self.store_count = 0
        self.neg_store_count = 0
        self.purge_count = 0
    
    def _paste_key(self, paste_id: str) -> str:
        return f"paste:{paste_id}"
    
    def _negative_key(self, paste_id: str) -> str:
        return f"neg:{paste_id}"
    
    async def get_paste(self, paste_id: str, fetch_fn: Callable[[], Awaitable[Optional[Dict[str, Any]]]]) -> Optional[Dict[str, Any]]:
        """Get paste from cache or fetch from storage with singleflight."""
        paste_key = self._paste_key(paste_id)
        neg_key = self._negative_key(paste_id)
        
        # Check cache first
        cached = await self._get_from_cache(paste_key)
        if cached is not None:
            self.hit_count += 1
            return cached
        
        # Check negative cache
        neg_cached = await self._get_from_cache(neg_key)
        if neg_cached is not None:
            self.hit_count += 1
            return None  # Negative cache hit
        
        self.miss_count += 1
        
        # Fetch from storage (with singleflight if enabled)
        if self.coalesce_reads:
            paste = await self.singleflight.do(paste_id, fetch_fn)
        else:
            paste = await fetch_fn()
        
        # Cache the result
        if paste:
            await self._set_in_cache(paste_key, paste, self.cache_ttl)
            self.store_count += 1
        else:
            await self._set_in_cache(neg_key, True, self.negative_ttl)
            self.neg_store_count += 1
        
        return paste
    
    async def store_paste(self, paste_id: str, paste: Dict[str, Any]):
        """Store paste in cache."""
        paste_key = self._paste_key(paste_id)
        await self._set_in_cache(paste_key, paste, self.cache_ttl)
        self.store_count += 1
    
    async def invalidate_paste(self, paste_id: str):
        """Remove paste from all caches."""
        paste_key = self._paste_key(paste_id)
        neg_key = self._negative_key(paste_id)
        
        await self.lru.delete(paste_key)
        await self.lru.delete(neg_key)
        await self.redis.delete(paste_key)
        await self.redis.delete(neg_key)
        
        self.purge_count += 1
    
    async def _get_from_cache(self, key: str) -> Optional[Any]:
        """Get from LRU first, then Redis."""
        # Try LRU first
        value = await self.lru.get(key)
        if value is not None:
            return value
        
        # Try Redis
        value = await self.redis.get(key)
        if value is not None:
            # Populate LRU
            await self.lru.set(key, value)
            return value
        
        return None
    
    async def _set_in_cache(self, key: str, value: Any, ttl: Optional[int] = None):
        """Set in both LRU and Redis."""
        await self.lru.set(key, value, ttl)
        await self.redis.set(key, value, ttl)
    
    def get_metrics(self) -> Dict[str, int]:
        """Get cache metrics."""
        total_requests = self.hit_count + self.miss_count
        hit_rate = (self.hit_count / total_requests * 100) if total_requests > 0 else 0
        
        return {
            'hits': self.hit_count,
            'misses': self.miss_count,
            'stores': self.store_count,
            'neg_stores': self.neg_store_count,
            'purges': self.purge_count,
            'hit_rate_percent': round(hit_rate, 2),
            'singleflight_groups': len(self.singleflight._groups)
        }
