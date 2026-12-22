import secrets
from typing import Optional

from fastapi import Header, HTTPException, Request

from app.config import settings
from app.core.cache import cache


async def require_admin(x_admin_api_key: Optional[str] = Header(None)) -> None:
    if settings.admin_api_key is None:
        raise HTTPException(503, "Admin API is disabled: ADMIN_API_KEY is not set")
    supplied = (x_admin_api_key or "").encode()
    if not secrets.compare_digest(supplied, settings.admin_api_key.encode()):
        raise HTTPException(401, "Invalid admin API key")


def rate_limit(bucket: str, per_minute: int):
    async def check(request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        if await cache.hit(f"{bucket}:{client}") > per_minute:
            raise HTTPException(
                429, "Too many requests, try again in a minute", headers={"Retry-After": "60"}
            )

    return check


def origin_allowed(origin: Optional[str]) -> bool:
    """Browsers always send Origin on a WebSocket; other clients may leave it out."""
    return origin is None or origin in settings.cors_origins
