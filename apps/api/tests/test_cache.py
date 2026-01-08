"""Unit tests for cache hit/miss + negative cache TTL."""
import pytest
import asyncio
from src.cache import PasteCache, LRUCache, SingleFlight
from src.ids import generate_id

@pytest.fixture
async def cache():
    """Create a test cache instance without Redis."""
    return PasteCache()

@pytest.fixture
async def lru_cache():
    """Create a test LRU cache."""
    return LRUCache(max_size=10)

@pytest.mark.asyncio
async def test_lru_cache_basic_operations(lru_cache):
    """Test basic LRU cache operations."""
    # Set and get
    await lru_cache.set("key1", "value1")
    value = await lru_cache.get("key1")
    assert value == "value1"
    
    # Get non-existent key
    value = await lru_cache.get("nonexistent")
    assert value is None
    
    # Delete
    await lru_cache.delete("key1")
    value = await lru_cache.get("key1")
    assert value is None

@pytest.mark.asyncio
async def test_lru_cache_capacity(lru_cache):
    """Test LRU cache capacity management."""
    # Fill beyond capacity
    for i in range(15):
        await lru_cache.set(f"key{i}", f"value{i}")
    
    # Oldest keys should be evicted
    value = await lru_cache.get("key0")
    assert value is None
    
    # Newest keys should remain
    value = await lru_cache.get("key14")
    assert value == "value14"

@pytest.mark.asyncio
async def test_paste_cache_hit_miss(cache):
    """Test cache hit and miss scenarios."""
    paste_id = generate_id()
    paste_data = {
        'id': paste_id,
        'content': 'test content',
        'created_at': 1000000000,
        'expires_at': None,
        'burn_after_read': False,
        'title': 'Test',
        'syntax': 'plain'
    }
    
    # Initial metrics
    initial_metrics = cache.get_metrics()
    
    # Cache miss - should call fetch function
    fetch_called = False
    async def fetch_fn():
        nonlocal fetch_called
        fetch_called = True
        return paste_data
    
    result = await cache.get_paste(paste_id, fetch_fn)
    assert result == paste_data
    assert fetch_called
    
    # Check metrics updated
    metrics = cache.get_metrics()
    assert metrics['misses'] == initial_metrics['misses'] + 1
    assert metrics['stores'] == initial_metrics['stores'] + 1
    
    # Cache hit - should not call fetch function
    fetch_called = False
    result = await cache.get_paste(paste_id, fetch_fn)
    assert result == paste_data
    assert not fetch_called
    
    # Check metrics updated
    metrics = cache.get_metrics()
    assert metrics['hits'] == initial_metrics['hits'] + 1

@pytest.mark.asyncio
async def test_negative_cache(cache):
    """Test negative caching for non-existent pastes."""
    paste_id = generate_id()
    
    # Fetch non-existent paste
    async def fetch_fn():
        return None
    
    result = await cache.get_paste(paste_id, fetch_fn)
    assert result is None
    
    # Should be cached as negative result
    metrics = cache.get_metrics()
    assert metrics['neg_stores'] > 0
    
    # Second fetch should hit negative cache
    fetch_called = False
    async def fetch_fn_2():
        nonlocal fetch_called
        fetch_called = True
        return None
    
    result = await cache.get_paste(paste_id, fetch_fn_2)
    assert result is None
    assert not fetch_called  # Should hit negative cache

@pytest.mark.asyncio
async def test_cache_invalidation(cache):
    """Test cache invalidation."""
    paste_id = generate_id()
    paste_data = {
        'id': paste_id,
        'content': 'test content',
        'burn_after_read': False
    }
    
    # Store in cache
    await cache.store_paste(paste_id, paste_data)
    
    # Verify cached
    async def fetch_fn():
        return None  # Should not be called
    
    result = await cache.get_paste(paste_id, fetch_fn)
    assert result == paste_data
    
    # Invalidate
    await cache.invalidate_paste(paste_id)
    
    # Should miss cache now
    fetch_called = False
    async def fetch_fn_2():
        nonlocal fetch_called
        fetch_called = True
        return None
    
    result = await cache.get_paste(paste_id, fetch_fn_2)
    assert result is None
    assert fetch_called

@pytest.mark.asyncio
async def test_singleflight():
    """Test singleflight coalescing."""
    sf = SingleFlight()
    call_count = 0
    
    async def expensive_operation():
        nonlocal call_count
        call_count += 1
        await asyncio.sleep(0.1)  # Simulate work
        return f"result_{call_count}"
    
    # Start multiple concurrent operations with same key
    tasks = [
        sf.do("same_key", expensive_operation)
        for _ in range(5)
    ]
    
    results = await asyncio.gather(*tasks)
    
    # Should only call the function once
    assert call_count == 1
    
    # All results should be the same
    assert all(result == "result_1" for result in results)

@pytest.mark.asyncio
async def test_singleflight_different_keys():
    """Test singleflight with different keys."""
    sf = SingleFlight()
    call_count = 0
    
    async def expensive_operation():
        nonlocal call_count
        call_count += 1
        await asyncio.sleep(0.05)
        return f"result_{call_count}"
    
    # Different keys should not coalesce
    task1 = sf.do("key1", expensive_operation)
    task2 = sf.do("key2", expensive_operation)
    
    results = await asyncio.gather(task1, task2)
    
    # Should call function twice (different keys)
    assert call_count == 2
    assert len(set(results)) == 2  # Different results

@pytest.mark.asyncio
async def test_cache_metrics(cache):
    """Test cache metrics collection."""
    paste_id = generate_id()
    
    # Initial metrics
    initial_metrics = cache.get_metrics()
    assert 'hits' in initial_metrics
    assert 'misses' in initial_metrics
    assert 'hit_rate_percent' in initial_metrics
    
    # Generate some cache activity
    async def fetch_fn():
        return {'id': paste_id, 'content': 'test'}
    
    # Miss
    await cache.get_paste(paste_id, fetch_fn)
    
    # Hit
    await cache.get_paste(paste_id, fetch_fn)
    
    # Check metrics updated correctly
    metrics = cache.get_metrics()
    assert metrics['misses'] == initial_metrics['misses'] + 1
    assert metrics['hits'] == initial_metrics['hits'] + 1
    
    # Hit rate should be calculated
    total = metrics['hits'] + metrics['misses']
    if total > 0:
        expected_rate = metrics['hits'] / total * 100
        assert abs(metrics['hit_rate_percent'] - expected_rate) < 0.01
