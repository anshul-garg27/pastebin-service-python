"""Unit tests for rate limit buckets."""
import pytest
import asyncio
import time
from src.ratelimit import RateLimiter, TokenBucket

@pytest.fixture
async def rate_limiter():
    """Create a test rate limiter without Redis."""
    return RateLimiter()

def test_token_bucket_basic():
    """Test basic token bucket functionality."""
    bucket = TokenBucket(capacity=5, refill_rate=1.0)
    bucket.tokens = 5  # Start full
    
    # Should be able to consume tokens
    assert bucket.consume(1) is True
    assert bucket.consume(3) is True
    assert bucket.consume(1) is True
    
    # Should fail when empty
    assert bucket.consume(1) is False

def test_token_bucket_refill():
    """Test token bucket refill over time."""
    bucket = TokenBucket(capacity=5, refill_rate=2.0)  # 2 tokens per second
    bucket.tokens = 0
    bucket.last_refill = time.time() - 1.0  # 1 second ago
    
    # Should refill 2 tokens
    assert bucket.consume(1) is True
    assert bucket.consume(1) is True
    assert bucket.consume(1) is False

def test_token_bucket_capacity_limit():
    """Test that tokens don't exceed capacity."""
    bucket = TokenBucket(capacity=3, refill_rate=10.0)
    bucket.tokens = 0
    bucket.last_refill = time.time() - 10.0  # 10 seconds ago
    
    # Should cap at capacity (3), not add 100 tokens
    assert bucket.consume(3) is True
    assert bucket.consume(1) is False

@pytest.mark.asyncio
async def test_create_rate_limiting(rate_limiter):
    """Test create rate limiting."""
    ip = "192.168.1.100"
    
    # Should allow initial requests
    for _ in range(rate_limiter.create_rpm):
        allowed = await rate_limiter.check_create_rate(ip)
        assert allowed is True
    
    # Should block after limit
    allowed = await rate_limiter.check_create_rate(ip)
    assert allowed is False
    
    # Metrics should be updated
    metrics = rate_limiter.get_metrics()
    assert metrics['create_blocks'] > 0

@pytest.mark.asyncio
async def test_read_rate_limiting(rate_limiter):
    """Test read rate limiting."""
    ip = "192.168.1.101"
    
    # Should allow initial requests
    for _ in range(rate_limiter.read_rps):
        allowed = await rate_limiter.check_read_rate(ip)
        assert allowed is True
    
    # Should block after limit
    allowed = await rate_limiter.check_read_rate(ip)
    assert allowed is False
    
    # Metrics should be updated
    metrics = rate_limiter.get_metrics()
    assert metrics['read_blocks'] > 0

@pytest.mark.asyncio
async def test_different_ips(rate_limiter):
    """Test that different IPs have separate limits."""
    ip1 = "192.168.1.100"
    ip2 = "192.168.1.101"
    
    # Exhaust limit for IP1
    for _ in range(rate_limiter.create_rpm + 1):
        await rate_limiter.check_create_rate(ip1)
    
    # IP1 should be blocked
    allowed = await rate_limiter.check_create_rate(ip1)
    assert allowed is False
    
    # IP2 should still be allowed
    allowed = await rate_limiter.check_create_rate(ip2)
    assert allowed is True

@pytest.mark.asyncio
async def test_rate_limiter_metrics(rate_limiter):
    """Test rate limiter metrics."""
    initial_metrics = rate_limiter.get_metrics()
    
    # Generate some blocks
    ip = "192.168.1.102"
    
    # Exhaust create limit
    for _ in range(rate_limiter.create_rpm + 5):
        await rate_limiter.check_create_rate(ip)
    
    # Exhaust read limit  
    for _ in range(rate_limiter.read_rps + 3):
        await rate_limiter.check_read_rate(ip)
    
    # Check metrics updated
    metrics = rate_limiter.get_metrics()
    assert metrics['create_blocks'] >= initial_metrics['create_blocks'] + 5
    assert metrics['read_blocks'] >= initial_metrics['read_blocks'] + 3
    assert metrics['local_buckets'] > 0

@pytest.mark.asyncio
async def test_bucket_cleanup(rate_limiter):
    """Test cleanup of old buckets."""
    # Create some buckets
    await rate_limiter.check_create_rate("192.168.1.103")
    await rate_limiter.check_read_rate("192.168.1.104")
    
    initial_count = len(rate_limiter.local_buckets)
    assert initial_count > 0
    
    # Manually trigger cleanup (modify timestamps to simulate old buckets)
    cutoff = time.time() - 3700  # Over an hour ago
    for bucket in rate_limiter.local_buckets.values():
        bucket.last_refill = cutoff
    
    # Trigger cleanup by checking any rate
    await rate_limiter.check_create_rate("192.168.1.105")
    
    # Old buckets should be cleaned up, plus the new one
    assert len(rate_limiter.local_buckets) == 1

@pytest.mark.asyncio 
async def test_concurrent_rate_limiting(rate_limiter):
    """Test rate limiting under concurrent load."""
    ip = "192.168.1.106"
    
    # Run many concurrent checks
    tasks = [
        rate_limiter.check_create_rate(ip)
        for _ in range(rate_limiter.create_rpm + 20)
    ]
    
    results = await asyncio.gather(*tasks)
    
    # Should allow exactly the limit
    allowed_count = sum(1 for result in results if result)
    assert allowed_count == rate_limiter.create_rpm
    
    # Rest should be blocked
    blocked_count = sum(1 for result in results if not result)
    assert blocked_count == 20
