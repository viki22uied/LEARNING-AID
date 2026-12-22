"""Redis for the response cache and rate limits. Without it, rate limits are per process."""

import logging
import time
from typing import Dict, Optional, Tuple

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import settings

logger = logging.getLogger(__name__)
PREFIX = "learning-aid:"


class Cache:
    def __init__(self) -> None:
        self._redis = (
            Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
            if settings.redis_url
            else None
        )
        self._retry_at = 0.0
        self._windows: Dict[str, Tuple[int, int]] = {}

    def _available(self) -> bool:
        return self._redis is not None and time.monotonic() >= self._retry_at

    def _failed(self, exc: Exception) -> None:
        self._retry_at = time.monotonic() + 30
        logger.warning("Redis unavailable, retrying in 30s: %s", exc)

    async def status(self) -> str:
        if self._redis is None:
            return "disabled"
        try:
            await self._redis.ping()
            self._retry_at = 0.0
            return "connected"
        except (RedisError, OSError):
            return "unavailable"

    async def get(self, key: str) -> Optional[bytes]:
        if self._available():
            try:
                return await self._redis.get(PREFIX + "cache:" + key)
            except (RedisError, OSError) as exc:
                self._failed(exc)
        return None

    async def set(self, key: str, value: str) -> None:
        if self._available():
            try:
                await self._redis.set(PREFIX + "cache:" + key, value, ex=settings.cache_ttl_seconds)
            except (RedisError, OSError) as exc:
                self._failed(exc)

    async def clear(self) -> int:
        """Delete cached responses and return how many there were."""
        if self._redis is None:
            return 0
        keys = [key async for key in self._redis.scan_iter(PREFIX + "cache:*", count=500)]
        return await self._redis.delete(*keys) if keys else 0

    async def hit(self, key: str) -> int:
        """Count one use of `key` in the current minute and return the total."""
        minute = int(time.time() // 60)
        if self._available():
            try:
                name = f"{PREFIX}rate:{key}:{minute}"
                async with self._redis.pipeline(transaction=True) as pipe:
                    count, _ = await pipe.incr(name).expire(name, 120).execute()
                return count
            except (RedisError, OSError) as exc:
                self._failed(exc)
        if len(self._windows) > 10_000:
            self._windows = {k: v for k, v in self._windows.items() if v[0] == minute}
        seen_minute, count = self._windows.get(key, (minute, 0))
        count = count + 1 if seen_minute == minute else 1
        self._windows[key] = (minute, count)
        return count

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()


cache = Cache()
