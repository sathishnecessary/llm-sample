"""Redis cache service."""
import hashlib
import json
from dataclasses import dataclass, asdict
from typing import Any, Optional

import redis.asyncio as redis

from app.config import get_settings

settings = get_settings()


@dataclass
class CacheEntry:
    """Cache entry structure."""
    response: dict
    source: str  # "db" or "external"
    part_number: Optional[str] = None
    part_type: Optional[str] = None


class CacheService:
    """Redis-based caching service."""

    def __init__(self):
        """Initialize Redis connection pool."""
        self._pool: Optional[redis.ConnectionPool] = None
        self._client: Optional[redis.Redis] = None

    async def connect(self) -> None:
        """Establish Redis connection."""
        self._pool = redis.ConnectionPool.from_url(
            settings.redis_url,
            decode_responses=True,
            max_connections=10
        )
        self._client = redis.Redis(connection_pool=self._pool)

    async def disconnect(self) -> None:
        """Close Redis connection."""
        if self._client:
            await self._client.close()
        if self._pool:
            await self._pool.disconnect()

    def _generate_key(self, query: str) -> str:
        """Generate cache key from query hash."""
        query_hash = hashlib.sha256(query.lower().strip().encode()).hexdigest()[:16]
        return f"chatbot:response:{query_hash}"

    async def get(self, query: str) -> Optional[CacheEntry]:
        """Retrieve cached response for query."""
        if not self._client:
            return None

        try:
            key = self._generate_key(query)
            data = await self._client.get(key)
            if data:
                parsed = json.loads(data)
                return CacheEntry(
                    response=parsed["response"],
                    source=parsed["source"],
                    part_number=parsed.get("part_number"),
                    part_type=parsed.get("part_type")
                )
        except Exception:
            pass
        return None

    async def set(
        self,
        query: str,
        response: dict,
        source: str,
        part_number: Optional[str] = None,
        part_type: Optional[str] = None
    ) -> None:
        """Cache response for query."""
        if not self._client:
            return

        try:
            key = self._generate_key(query)
            entry = CacheEntry(
                response=response,
                source=source,
                part_number=part_number,
                part_type=part_type
            )
            await self._client.setex(
                key,
                settings.cache_ttl,
                json.dumps(asdict(entry))
            )
        except Exception:
            pass

    async def delete(self, query: str) -> None:
        """Delete cached response for query."""
        if not self._client:
            return

        try:
            key = self._generate_key(query)
            await self._client.delete(key)
        except Exception:
            pass

    async def clear_all(self) -> None:
        """Clear all cached responses."""
        if not self._client:
            return

        try:
            cursor = 0
            while True:
                cursor, keys = await self._client.scan(cursor, match="chatbot:*", count=100)
                if keys:
                    await self._client.delete(*keys)
                if cursor == 0:
                    break
        except Exception:
            pass
