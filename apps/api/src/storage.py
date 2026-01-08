"""SQLite DAO for paste storage."""
import aiosqlite
import time
import os
import logging
from typing import Optional, Dict, Any, List
from .utils import current_timestamp

logger = logging.getLogger(__name__)

class PasteStorage:
    def __init__(self, db_path: str = "pastes.db"):
        self.db_path = db_path
    
    async def init_db(self):
        """Initialize database schema."""
        async with aiosqlite.connect(self.db_path) as db:
            with open('db/schema.sql', 'r') as f:
                await db.executescript(f.read())
            await db.commit()
    
    async def create_paste(self, id: str, content: str, title: Optional[str], 
                          syntax: str, expires_at: Optional[int], 
                          burn_after_read: bool) -> Dict[str, Any]:
        """Create a new paste."""
        now = current_timestamp()
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO pastes (id, content, title, syntax, created_at, 
                                  expires_at, burn_after_read, deleted, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """, (id, content, title, syntax, now, expires_at, 
                  1 if burn_after_read else 0, now))
            await db.commit()
        
        return {
            'id': id,
            'content': content,
            'title': title,
            'syntax': syntax,
            'created_at': now,
            'expires_at': expires_at,
            'burn_after_read': burn_after_read,
            'updated_at': now
        }
    
    async def get_paste(self, id: str) -> Optional[Dict[str, Any]]:
        """Get a paste by ID if it exists and is not expired/deleted."""
        now = current_timestamp()
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("""
                SELECT * FROM pastes 
                WHERE id = ? AND deleted = 0 
                AND (expires_at IS NULL OR expires_at > ?)
            """, (id, now)) as cursor:
                row = await cursor.fetchone()
                
                if not row:
                    return None
                
                return {
                    'id': row['id'],
                    'content': row['content'],
                    'title': row['title'],
                    'syntax': row['syntax'],
                    'created_at': row['created_at'],
                    'expires_at': row['expires_at'],
                    'burn_after_read': bool(row['burn_after_read']),
                    'updated_at': row['updated_at']
                }
    
    async def update_paste(self, id: str, content: str, title: Optional[str],
                          syntax: Optional[str], expires_at: Optional[int]) -> bool:
        """Update an existing paste if it's not expired/deleted/burned."""
        now = current_timestamp()
        
        async with aiosqlite.connect(self.db_path) as db:
            # Check if paste exists and is updatable
            async with db.execute("""
                SELECT burn_after_read FROM pastes 
                WHERE id = ? AND deleted = 0 
                AND (expires_at IS NULL OR expires_at > ?)
            """, (id, now)) as cursor:
                row = await cursor.fetchone()
                
                if not row or row[0]:  # Not found or burn_after_read
                    return False
            
            # Update the paste
            await db.execute("""
                UPDATE pastes 
                SET content = ?, title = ?, syntax = COALESCE(?, syntax),
                    expires_at = ?, updated_at = ?
                WHERE id = ?
            """, (content, title, syntax, expires_at, now, id))
            await db.commit()
            
            return db.total_changes > 0
    
    async def delete_paste(self, id: str) -> bool:
        """Soft delete a paste."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE pastes SET deleted = 1, updated_at = ?
                WHERE id = ? AND deleted = 0
            """, (current_timestamp(), id))
            await db.commit()
            
            return db.total_changes > 0
    
    async def burn_paste(self, id: str) -> bool:
        """Mark a burn-after-read paste as deleted."""
        return await self.delete_paste(id)
    
    async def cleanup_expired(self) -> int:
        """Remove expired and deleted pastes. Returns count of cleaned up pastes."""
        now = current_timestamp()
        
        async with aiosqlite.connect(self.db_path) as db:
            # Get IDs to clean up for cache purging
            async with db.execute("""
                SELECT id FROM pastes 
                WHERE deleted = 1 OR (expires_at IS NOT NULL AND expires_at <= ?)
            """, (now,)) as cursor:
                ids_to_clean = [row[0] for row in await cursor.fetchall()]
            
            # Delete expired and deleted pastes
            await db.execute("""
                DELETE FROM pastes 
                WHERE deleted = 1 OR (expires_at IS NOT NULL AND expires_at <= ?)
            """, (now,))
            await db.commit()
            
            cleaned_count = db.total_changes
            
            # Vacuum if enabled and we cleaned something
            if cleaned_count > 0 and os.getenv("VACUUM_AFTER_DELETES", "false").lower() == "true":
                logger.warning("Running VACUUM - this is expensive and for demo only")
                await db.execute("VACUUM")
            
            return cleaned_count
    
    async def get_stats(self) -> Dict[str, int]:
        """Get paste statistics for metrics."""
        now = current_timestamp()
        
        async with aiosqlite.connect(self.db_path) as db:
            stats = {}
            
            # Active pastes
            async with db.execute("""
                SELECT COUNT(*) FROM pastes 
                WHERE deleted = 0 AND (expires_at IS NULL OR expires_at > ?)
            """, (now,)) as cursor:
                stats['active'] = (await cursor.fetchone())[0]
            
            # Expired pastes
            async with db.execute("""
                SELECT COUNT(*) FROM pastes 
                WHERE deleted = 0 AND expires_at IS NOT NULL AND expires_at <= ?
            """, (now,)) as cursor:
                stats['expired'] = (await cursor.fetchone())[0]
            
            # Deleted pastes
            async with db.execute("""
                SELECT COUNT(*) FROM pastes WHERE deleted = 1
            """) as cursor:
                stats['deleted'] = (await cursor.fetchone())[0]
            
            # Burned pastes (subset of deleted)
            async with db.execute("""
                SELECT COUNT(*) FROM pastes WHERE deleted = 1 AND burn_after_read = 1
            """) as cursor:
                stats['burned'] = (await cursor.fetchone())[0]
            
            return stats
