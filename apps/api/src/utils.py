"""Utility functions for the Pastebin service."""
import time
import json
import logging
from typing import Any, Dict, Optional

def current_timestamp() -> int:
    """Get current Unix timestamp."""
    return int(time.time())

def format_json_response(data: Any) -> str:
    """Format data as JSON response."""
    return json.dumps(data, indent=2)

def parse_bool(value: str, default: bool = False) -> bool:
    """Parse a string to boolean."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ('true', '1', 'yes', 'on')
    return default

def get_client_ip(request) -> str:
    """Extract client IP from request."""
    # Check for forwarded headers first
    forwarded_for = request.headers.get('X-Forwarded-For')
    if forwarded_for:
        return forwarded_for.split(',')[0].strip()
    
    real_ip = request.headers.get('X-Real-IP')
    if real_ip:
        return real_ip
    
    # Fallback to direct connection
    return request.remote or '127.0.0.1'

def setup_logger(name: str, level: str = "INFO") -> logging.Logger:
    """Setup a logger with JSON formatting."""
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))
    
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    return logger
