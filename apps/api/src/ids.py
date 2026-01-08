"""ULID and base62 ID generators."""
import ulid
import secrets
import string
import os
from typing import Literal

ID_KIND = os.getenv("ID_KIND", "ulid")

def generate_id(kind: Literal["ulid", "random62"] = None) -> str:
    """Generate a unique ID based on the configured kind."""
    if kind is None:
        kind = ID_KIND
    
    if kind == "ulid":
        return str(ulid.new())
    elif kind == "random62":
        # Base62 alphabet (0-9, A-Z, a-z)
        alphabet = string.digits + string.ascii_uppercase + string.ascii_lowercase
        return ''.join(secrets.choice(alphabet) for _ in range(12))
    else:
        raise ValueError(f"Unknown ID kind: {kind}")

def is_valid_id(id_str: str) -> bool:
    """Validate an ID string."""
    if not id_str or len(id_str) < 8 or len(id_str) > 32:
        return False
    
    # Check if it's alphanumeric (covers both ULID and base62)
    return id_str.replace('-', '').replace('_', '').isalnum()
