"""HTTP handlers (CRUD, metrics, health) for the Pastebin API."""
import json
import logging
import os
import time
from aiohttp import web
from aiohttp.web_request import Request
from aiohttp.web_response import Response
from typing import Optional, Dict, Any

from .model import (
    CreatePasteRequest, UpdatePasteRequest, CreatePasteResponse,
    UpdatePasteResponse, GetPasteResponse, ErrorResponse
)
from .ids import generate_id
from .storage import PasteStorage
from .cache import PasteCache
from .ratelimit import RateLimiter
from .metrics import metrics
from .utils import get_client_ip, current_timestamp, parse_bool

logger = logging.getLogger(__name__)

# Global components (will be set by main.py)
storage: Optional[PasteStorage] = None
cache: Optional[PasteCache] = None
rate_limiter: Optional[RateLimiter] = None

DEFAULT_TTL_SEC = int(os.getenv("DEFAULT_TTL_SEC", 86400))
ALLOW_UPDATE = parse_bool(os.getenv("ALLOW_UPDATE", "true"))
ALLOW_BURN_AFTER_READ = parse_bool(os.getenv("ALLOW_BURN_AFTER_READ", "true"))

async def create_paste(request: Request) -> Response:
    """Create a new paste."""
    start_time = time.time()
    client_ip = get_client_ip(request)
    
    try:
        # Rate limiting
        if not await rate_limiter.check_create_rate(client_ip):
            metrics.record_request('/v1/pastes', 'POST', 429, time.time() - start_time)
            return web.json_response(
                {'error': 'Rate limit exceeded'}, 
                status=429
            )
        
        # Parse request
        data = await request.json()
        req = CreatePasteRequest(**data)
        
        # Generate ID and calculate expiry
        paste_id = generate_id()
        expires_at = None
        if req.ttl_sec:
            expires_at = current_timestamp() + req.ttl_sec
        elif DEFAULT_TTL_SEC > 0:
            expires_at = current_timestamp() + DEFAULT_TTL_SEC
        
        # Validate burn_after_read
        if req.burn_after_read and not ALLOW_BURN_AFTER_READ:
            return web.json_response(
                {'error': 'Burn after read not allowed'}, 
                status=400
            )
        
        # Store in database
        paste = await storage.create_paste(
            id=paste_id,
            content=req.content,
            title=req.title,
            syntax=req.syntax or "plain",
            expires_at=expires_at,
            burn_after_read=req.burn_after_read or False
        )
        
        # Cache the paste
        await cache.store_paste(paste_id, paste)
        
        # Record metrics
        content_size = len(req.content.encode('utf-8'))
        metrics.record_paste_created(content_size)
        metrics.record_request('/v1/pastes', 'POST', 201, time.time() - start_time)
        
        # Response
        response = CreatePasteResponse(id=paste_id, expires_at=expires_at)
        return web.json_response(response.dict(), status=201)
        
    except Exception as e:
        logger.error(f"Create paste error: {e}")
        metrics.record_request('/v1/pastes', 'POST', 500, time.time() - start_time)
        return web.json_response(
            {'error': 'Internal server error'}, 
            status=500
        )

async def get_paste(request: Request) -> Response:
    """Get a paste by ID."""
    start_time = time.time()
    client_ip = get_client_ip(request)
    paste_id = request.match_info['id']
    
    try:
        # Rate limiting
        if not await rate_limiter.check_read_rate(client_ip):
            metrics.record_request('/v1/pastes/{id}', 'GET', 429, time.time() - start_time)
            return web.json_response(
                {'error': 'Rate limit exceeded'}, 
                status=429
            )
        
        # Fetch from cache or storage
        async def fetch_from_storage():
            return await storage.get_paste(paste_id)
        
        paste = await cache.get_paste(paste_id, fetch_from_storage)
        
        if not paste:
            metrics.record_request('/v1/pastes/{id}', 'GET', 404, time.time() - start_time)
            return web.json_response({'error': 'Paste not found'}, status=404)
        
        # Handle burn after read
        if paste['burn_after_read']:
            # Delete the paste and invalidate cache
            await storage.burn_paste(paste_id)
            await cache.invalidate_paste(paste_id)
            logger.info(f"Burned paste {paste_id} after read")
        
        # Record metrics
        metrics.record_request('/v1/pastes/{id}', 'GET', 200, time.time() - start_time)
        
        # Build response
        response = GetPasteResponse(
            id=paste['id'],
            content=paste['content'],
            created_at=paste['created_at'],
            expires_at=paste['expires_at'],
            burn_after_read=paste['burn_after_read'],
            title=paste['title'],
            syntax=paste['syntax']
        )
        
        # Add headers
        headers = {
            'Cache-Control': 'no-store',
            'X-Paste-Expires-At': str(paste['expires_at']) if paste['expires_at'] else 'never'
        }
        
        if paste['expires_at']:
            remaining = paste['expires_at'] - current_timestamp()
            headers['X-Paste-Remaining-Sec'] = str(max(0, remaining))
        
        return web.json_response(response.dict(), headers=headers)
        
    except Exception as e:
        logger.error(f"Get paste error: {e}")
        metrics.record_request('/v1/pastes/{id}', 'GET', 500, time.time() - start_time)
        return web.json_response(
            {'error': 'Internal server error'}, 
            status=500
        )

async def update_paste(request: Request) -> Response:
    """Update an existing paste."""
    start_time = time.time()
    paste_id = request.match_info['id']
    
    try:
        if not ALLOW_UPDATE:
            metrics.record_request('/v1/pastes/{id}', 'PUT', 405, time.time() - start_time)
            return web.json_response(
                {'error': 'Updates not allowed'}, 
                status=405
            )
        
        # Parse request
        data = await request.json()
        req = UpdatePasteRequest(**data)
        
        # Calculate new expiry if provided
        expires_at = None
        if req.ttl_sec:
            expires_at = current_timestamp() + req.ttl_sec
        
        # Update in storage
        updated = await storage.update_paste(
            id=paste_id,
            content=req.content,
            title=req.title,
            syntax=req.syntax,
            expires_at=expires_at
        )
        
        if not updated:
            metrics.record_request('/v1/pastes/{id}', 'PUT', 404, time.time() - start_time)
            return web.json_response(
                {'error': 'Paste not found or cannot be updated'}, 
                status=404
            )
        
        # Invalidate cache
        await cache.invalidate_paste(paste_id)
        
        # Record metrics
        metrics.record_request('/v1/pastes/{id}', 'PUT', 200, time.time() - start_time)
        
        response = UpdatePasteResponse(updated=True, expires_at=expires_at)
        return web.json_response(response.dict())
        
    except Exception as e:
        logger.error(f"Update paste error: {e}")
        metrics.record_request('/v1/pastes/{id}', 'PUT', 500, time.time() - start_time)
        return web.json_response(
            {'error': 'Internal server error'}, 
            status=500
        )

async def delete_paste(request: Request) -> Response:
    """Delete a paste."""
    start_time = time.time()
    paste_id = request.match_info['id']
    
    try:
        # Delete from storage
        deleted = await storage.delete_paste(paste_id)
        
        if deleted:
            # Invalidate cache
            await cache.invalidate_paste(paste_id)
            status = 204
        else:
            status = 404
        
        metrics.record_request('/v1/pastes/{id}', 'DELETE', status, time.time() - start_time)
        return web.Response(status=status)
        
    except Exception as e:
        logger.error(f"Delete paste error: {e}")
        metrics.record_request('/v1/pastes/{id}', 'DELETE', 500, time.time() - start_time)
        return web.json_response(
            {'error': 'Internal server error'}, 
            status=500
        )

async def health_check(request: Request) -> Response:
    """Health check endpoint."""
    return web.json_response({'status': 'healthy'})

async def readiness_check(request: Request) -> Response:
    """Readiness check endpoint."""
    # Check database connectivity
    try:
        stats = await storage.get_stats()
        return web.json_response({'status': 'ready', 'stats': stats})
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return web.json_response(
            {'status': 'not ready', 'error': str(e)}, 
            status=503
        )

def setup_routes(app: web.Application):
    """Setup all routes for the application."""
    # CRUD routes
    app.router.add_post('/v1/pastes', create_paste)
    app.router.add_get('/v1/pastes/{id}', get_paste)
    app.router.add_put('/v1/pastes/{id}', update_paste)
    app.router.add_delete('/v1/pastes/{id}', delete_paste)
    
    # Health routes
    app.router.add_get('/healthz', health_check)
    app.router.add_get('/readyz', readiness_check)
    
    logger.info("Routes configured")

def setup_components(app: web.Application, storage_inst: PasteStorage, 
                    cache_inst: PasteCache, rate_limiter_inst: RateLimiter):
    """Setup global component references."""
    global storage, cache, rate_limiter
    storage = storage_inst
    cache = cache_inst
    rate_limiter = rate_limiter_inst
    
    # Store in app for cleanup worker access
    app['storage'] = storage
    app['cache'] = cache
    app['rate_limiter'] = rate_limiter
