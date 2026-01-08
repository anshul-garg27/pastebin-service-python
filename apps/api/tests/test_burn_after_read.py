"""Unit tests for burn-after-read functionality."""
import pytest
import asyncio
from src.storage import PasteStorage
from src.cache import PasteCache
from src.ids import generate_id
from src.utils import current_timestamp

@pytest.fixture
async def storage():
    """Create a test storage instance."""
    storage = PasteStorage(":memory:")
    await storage.init_db()
    return storage

@pytest.fixture
async def cache():
    """Create a test cache instance."""
    return PasteCache()

@pytest.mark.asyncio
async def test_burn_after_read_creation(storage, cache):
    """Test creating a burn-after-read paste."""
    paste_id = generate_id()
    content = "Secret message"
    
    paste = await storage.create_paste(
        id=paste_id,
        content=content,
        title="Secret",
        syntax="plain",
        expires_at=current_timestamp() + 3600,
        burn_after_read=True
    )
    
    assert paste['burn_after_read'] is True
    assert paste['content'] == content

@pytest.mark.asyncio
async def test_burn_after_read_deletion(storage, cache):
    """Test that burn-after-read deletes exactly once."""
    paste_id = generate_id()
    content = "Secret message"
    
    # Create burn-after-read paste
    await storage.create_paste(
        id=paste_id,
        content=content,
        title="Secret",
        syntax="plain",
        expires_at=current_timestamp() + 3600,
        burn_after_read=True
    )
    
    # First read should return the paste
    paste = await storage.get_paste(paste_id)
    assert paste is not None
    assert paste['content'] == content
    assert paste['burn_after_read'] is True
    
    # Burn the paste (simulate handler behavior)
    burned = await storage.burn_paste(paste_id)
    assert burned is True
    
    # Second read should return None
    paste = await storage.get_paste(paste_id)
    assert paste is None

@pytest.mark.asyncio
async def test_burn_after_read_cache_invalidation(storage, cache):
    """Test cache invalidation after burn."""
    paste_id = generate_id()
    content = "Secret message"
    
    # Create and cache the paste
    paste = await storage.create_paste(
        id=paste_id,
        content=content,
        title="Secret",
        syntax="plain",
        expires_at=current_timestamp() + 3600,
        burn_after_read=True
    )
    
    await cache.store_paste(paste_id, paste)
    
    # Verify it's cached
    async def fetch_fn():
        return await storage.get_paste(paste_id)
    
    cached_paste = await cache.get_paste(paste_id, fetch_fn)
    assert cached_paste is not None
    assert cached_paste['content'] == content
    
    # Burn the paste and invalidate cache
    await storage.burn_paste(paste_id)
    await cache.invalidate_paste(paste_id)
    
    # Cache should no longer return the paste
    cached_paste = await cache.get_paste(paste_id, fetch_fn)
    assert cached_paste is None

@pytest.mark.asyncio
async def test_normal_paste_not_burned(storage, cache):
    """Test that normal pastes are not auto-deleted."""
    paste_id = generate_id()
    content = "Normal message"
    
    # Create normal paste (not burn-after-read)
    await storage.create_paste(
        id=paste_id,
        content=content,
        title="Normal",
        syntax="plain",
        expires_at=current_timestamp() + 3600,
        burn_after_read=False
    )
    
    # Multiple reads should work
    for _ in range(3):
        paste = await storage.get_paste(paste_id)
        assert paste is not None
        assert paste['content'] == content
        assert paste['burn_after_read'] is False

@pytest.mark.asyncio
async def test_burn_after_read_already_deleted(storage, cache):
    """Test burning an already deleted paste."""
    paste_id = generate_id()
    
    # Create paste
    await storage.create_paste(
        id=paste_id,
        content="test",
        title=None,
        syntax="plain",
        expires_at=current_timestamp() + 3600,
        burn_after_read=True
    )
    
    # Burn it once
    burned = await storage.burn_paste(paste_id)
    assert burned is True
    
    # Try to burn again
    burned = await storage.burn_paste(paste_id)
    assert burned is False  # Already deleted

@pytest.mark.asyncio
async def test_burn_after_read_with_expiry(storage, cache):
    """Test burn-after-read with short expiry."""
    paste_id = generate_id()
    
    # Create with very short expiry
    past_time = current_timestamp() - 10  # Already expired
    await storage.create_paste(
        id=paste_id,
        content="test",
        title=None,
        syntax="plain",
        expires_at=past_time,
        burn_after_read=True
    )
    
    # Should not be retrievable due to expiry
    paste = await storage.get_paste(paste_id)
    assert paste is None
