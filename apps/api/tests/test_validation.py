"""Unit tests for size/TTL validation and cap enforcement."""
import pytest
from pydantic import ValidationError
from src.model import CreatePasteRequest, UpdatePasteRequest

def test_content_size_validation():
    """Test content size validation."""
    # Valid content
    req = CreatePasteRequest(content="Hello world")
    assert req.content == "Hello world"
    
    # Max size content (should pass)
    max_content = "x" * 1048576  # 1MB
    req = CreatePasteRequest(content=max_content)
    assert len(req.content) == 1048576
    
    # Oversized content (should fail)
    oversized = "x" * (1048576 + 1)
    with pytest.raises(ValidationError) as exc_info:
        CreatePasteRequest(content=oversized)
    assert "Content exceeds" in str(exc_info.value)

def test_ttl_validation():
    """Test TTL validation."""
    # Valid TTL
    req = CreatePasteRequest(content="test", ttl_sec=3600)
    assert req.ttl_sec == 3600
    
    # Min TTL
    req = CreatePasteRequest(content="test", ttl_sec=1)
    assert req.ttl_sec == 1
    
    # Max TTL
    req = CreatePasteRequest(content="test", ttl_sec=2592000)
    assert req.ttl_sec == 2592000
    
    # Invalid TTL (too small)
    with pytest.raises(ValidationError):
        CreatePasteRequest(content="test", ttl_sec=0)
    
    # Invalid TTL (too large)
    with pytest.raises(ValidationError):
        CreatePasteRequest(content="test", ttl_sec=2592001)

def test_optional_fields():
    """Test optional field validation."""
    # Minimal request
    req = CreatePasteRequest(content="test")
    assert req.content == "test"
    assert req.ttl_sec is None
    assert req.burn_after_read is False
    assert req.title is None
    assert req.syntax == "plain"
    
    # With all optional fields
    req = CreatePasteRequest(
        content="test",
        ttl_sec=3600,
        burn_after_read=True,
        title="Test Paste",
        syntax="python"
    )
    assert req.ttl_sec == 3600
    assert req.burn_after_read is True
    assert req.title == "Test Paste"
    assert req.syntax == "python"

def test_title_length_validation():
    """Test title length validation."""
    # Valid title
    req = CreatePasteRequest(content="test", title="Short title")
    assert req.title == "Short title"
    
    # Max length title
    long_title = "x" * 200
    req = CreatePasteRequest(content="test", title=long_title)
    assert len(req.title) == 200
    
    # Too long title
    with pytest.raises(ValidationError):
        CreatePasteRequest(content="test", title="x" * 201)

def test_syntax_validation():
    """Test syntax field validation."""
    # Valid syntax
    req = CreatePasteRequest(content="test", syntax="python")
    assert req.syntax == "python"
    
    # Max length syntax
    long_syntax = "x" * 50
    req = CreatePasteRequest(content="test", syntax=long_syntax)
    assert len(req.syntax) == 50
    
    # Too long syntax
    with pytest.raises(ValidationError):
        CreatePasteRequest(content="test", syntax="x" * 51)

def test_update_request_validation():
    """Test UpdatePasteRequest validation."""
    # Valid update
    req = UpdatePasteRequest(content="updated content")
    assert req.content == "updated content"
    
    # With optional fields
    req = UpdatePasteRequest(
        content="updated",
        ttl_sec=7200,
        title="Updated Title",
        syntax="json"
    )
    assert req.ttl_sec == 7200
    assert req.title == "Updated Title"
    assert req.syntax == "json"
    
    # Size validation still applies
    with pytest.raises(ValidationError):
        UpdatePasteRequest(content="x" * (1048576 + 1))

def test_unicode_content():
    """Test Unicode content handling."""
    # Unicode content
    unicode_content = "Hello 世界! 🌍 emoji"
    req = CreatePasteRequest(content=unicode_content)
    assert req.content == unicode_content
    
    # Large Unicode content (should count bytes properly)
    # Each Unicode char can be multiple bytes
    large_unicode = "🌍" * 300000  # Each emoji is ~4 bytes
    with pytest.raises(ValidationError) as exc_info:
        CreatePasteRequest(content=large_unicode)
    assert "Content exceeds" in str(exc_info.value)
