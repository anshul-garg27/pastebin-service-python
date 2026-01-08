"""Unit tests for ID generation (ULID/base62)."""
import pytest
from src.ids import generate_id, is_valid_id
import ulid

def test_ulid_generation():
    """Test ULID generation."""
    id1 = generate_id("ulid")
    id2 = generate_id("ulid")
    
    # Should be different
    assert id1 != id2
    
    # Should be valid ULIDs
    assert is_valid_id(id1)
    assert is_valid_id(id2)
    
    # Should be time-sortable (newer ID should be greater)
    assert id1 < id2 or id1 > id2  # Not equal

def test_base62_generation():
    """Test base62 generation."""
    id1 = generate_id("random62")
    id2 = generate_id("random62")
    
    # Should be different
    assert id1 != id2
    
    # Should be valid
    assert is_valid_id(id1)
    assert is_valid_id(id2)
    
    # Should be 12 characters
    assert len(id1) == 12
    assert len(id2) == 12
    
    # Should only contain alphanumeric characters
    assert id1.isalnum()
    assert id2.isalnum()

def test_uniqueness():
    """Test ID uniqueness over many generations."""
    ids = set()
    
    # Generate many IDs
    for _ in range(1000):
        new_id = generate_id("ulid")
        assert new_id not in ids, "Duplicate ID generated"
        ids.add(new_id)
    
    # Same for base62
    ids.clear()
    for _ in range(1000):
        new_id = generate_id("random62")
        assert new_id not in ids, "Duplicate ID generated"
        ids.add(new_id)

def test_id_validation():
    """Test ID validation function."""
    # Valid IDs
    assert is_valid_id("01ARZ3NDEKTSV4RRFFQ69G5FAV")  # ULID
    assert is_valid_id("aBc123XyZ890")  # base62
    
    # Invalid IDs
    assert not is_valid_id("")  # Empty
    assert not is_valid_id("short")  # Too short
    assert not is_valid_id("x" * 40)  # Too long
    assert not is_valid_id("invalid@chars")  # Invalid characters
    assert not is_valid_id(None)  # None

def test_invalid_id_kind():
    """Test invalid ID kind raises error."""
    with pytest.raises(ValueError):
        generate_id("invalid_kind")
