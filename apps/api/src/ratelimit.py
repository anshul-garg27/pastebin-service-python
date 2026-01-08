"""Token bucket rate limiting (per-IP)."""
import asyncio
import time
import os
import logging
from typing import Dict, Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

@dataclass
class TokenBucket:
    capacity: int
    tokens: float = field(default=0)
    last_refill: float = field(default_factory=time.time)
    refill_rate: float = field(default=1.0)  # tokens per second
    
    def consume(self, tokens: int = 1) -> bool:
        """Attempt to consume tokens. Returns True if successful."""
        now = time.time()
        
        # Refill tokens based on time elapsed
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now
        
        # Try to consume
        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        
        return False

class RateLimiter:
    def __init__(self, redis_client=None):
        self.redis = redis_client
        self.local_buckets: Dict[str, TokenBucket] = {}
        self.cleanup_interval = 300  # Clean up old buckets every 5 minutes
        self.last_cleanup = time.time()
        self._lock = asyncio.Lock()
        
        # Rate limit config
        self.create_rpm = int(os.getenv("CREATE_RPM_PER_IP", 60))
        self.read_rps = int(os.getenv("READ_RPS_PER_IP", 50))
        
        # Metrics
        self.create_blocks = 0
        self.read_blocks = 0
    
    async def check_create_rate(self, ip: str) -> bool:
        """Check if IP can create a paste. Returns True if allowed."""
        key = f"rl:create:{ip}"
        
        if self.redis:
            allowed = await self._check_redis_rate(key, self.create_rpm, 60)
        else:
            allowed = await self._check_local_rate(key, self.create_rpm, self.create_rpm / 60.0)
        
        if not allowed:
            self.create_blocks += 1
            logger.warning(f"Create rate limit exceeded for IP: {ip}")
        
        return allowed
    
    async def check_read_rate(self, ip: str) -> bool:
        """Check if IP can read a paste. Returns True if allowed."""
        key = f"rl:read:{ip}"
        
        if self.redis:
            allowed = await self._check_redis_rate(key, self.read_rps, 1)
        else:
            allowed = await self._check_local_rate(key, self.read_rps, self.read_rps)
        
        if not allowed:
            self.read_blocks += 1
            logger.warning(f"Read rate limit exceeded for IP: {ip}")
        
        return allowed
    
    async def _check_redis_rate(self, key: str, limit: int, window_sec: int) -> bool:
        """Check rate limit using Redis sliding window."""
        try:
            pipe = self.redis.pipeline()
            now = time.time()
            window_start = now - window_sec
            
            # Remove old entries
            pipe.zremrangebyscore(key, 0, window_start)
            
            # Count current entries
            pipe.zcard(key)
            
            # Add current request
            pipe.zadd(key, {str(now): now})
            
            # Set expiration
            pipe.expire(key, window_sec)
            
            results = await pipe.execute()
            current_count = results[1]
            
            return current_count < limit
            
        except Exception as e:
            logger.warning(f"Redis rate limit error: {e}, allowing request")
            return True  # Fail open
    
    async def _check_local_rate(self, key: str, capacity: int, refill_rate: float) -> bool:
        """Check rate limit using local token bucket."""
        async with self._lock:
            # Cleanup old buckets periodically
            now = time.time()
            if now - self.last_cleanup > self.cleanup_interval:
                await self._cleanup_old_buckets()
                self.last_cleanup = now
            
            # Get or create bucket
            if key not in self.local_buckets:
                self.local_buckets[key] = TokenBucket(
                    capacity=capacity,
                    tokens=capacity,
                    refill_rate=refill_rate
                )
            
            bucket = self.local_buckets[key]
            return bucket.consume(1)
    
    async def _cleanup_old_buckets(self):
        """Remove buckets that haven't been used in the last hour."""
        cutoff = time.time() - 3600
        keys_to_remove = [
            key for key, bucket in self.local_buckets.items()
            if bucket.last_refill < cutoff
        ]
        
        for key in keys_to_remove:
            del self.local_buckets[key]
        
        if keys_to_remove:
            logger.info(f"Cleaned up {len(keys_to_remove)} old rate limit buckets")
    
    def get_metrics(self) -> Dict[str, int]:
        """Get rate limiting metrics."""
        return {
            'create_blocks': self.create_blocks,
            'read_blocks': self.read_blocks,
            'local_buckets': len(self.local_buckets)
        }
