import asyncio
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, AsyncIterator, Dict, FrozenSet, List, Optional
from urllib.parse import urlsplit

import aiohttp

from app.config import settings

MAX_RESPONSE_BYTES = 30 * 1024 * 1024
MAX_ATTEMPTS = 5
RETRY_STATUSES = {429, 500, 502, 503, 504}


class HarvestError(Exception):
    pass


@dataclass
class HarvestedResource:
    title: str
    type: str
    url: str
    description: str
    text: str
    license_type: str
    license_url: Optional[str]
    source_platform: str
    authors: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    language: str = "en"
    published_at: Optional[datetime] = None


class Throttle:
    """Spaces out requests. Shared by every harvester that uses the same operator's servers."""

    def __init__(self) -> None:
        self._next = 0.0

    async def wait(self, delay: float) -> None:
        now = time.monotonic()
        turn = max(now, self._next)
        self._next = turn + delay
        await asyncio.sleep(turn - now)

    def back_off(self, seconds: float) -> None:
        self._next = max(self._next, time.monotonic() + seconds)


THROTTLES: Dict[str, Throttle] = defaultdict(Throttle)


class Harvester:
    """Base class: polite HTTP against a fixed set of hosts, plus a search method."""

    name: str
    operator: str
    hosts: FrozenSet[str]
    delay_seconds: float = 0.5

    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=45),
            headers={"User-Agent": settings.harvest_user_agent},
        )
        return self

    async def __aexit__(self, *_exc) -> None:
        await self._session.close()

    def search(self, subject: str, limit: int) -> AsyncIterator[HarvestedResource]:
        raise NotImplementedError

    def _check_url(self, url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in self.hosts:
            raise HarvestError(f"{self.name}: refusing to fetch {url}")

    async def fetch(self, url: str, params: Optional[Dict[str, Any]] = None) -> bytes:
        self._check_url(url)
        throttle = THROTTLES[self.operator]
        for attempt in range(MAX_ATTEMPTS):
            last = attempt == MAX_ATTEMPTS - 1
            await throttle.wait(self.delay_seconds)
            try:
                async with self._session.get(url, params=params) as response:
                    self._check_url(str(response.url))
                    if response.status in RETRY_STATUSES and not last:
                        asked = response.headers.get("Retry-After", "")
                        seconds = int(asked) if asked.isdigit() else 3 * 2**attempt
                        throttle.back_off(min(seconds, 60))
                        continue
                    if response.status != 200:
                        raise HarvestError(f"{self.name}: HTTP {response.status} from {url}")
                    body = bytearray()
                    async for block in response.content.iter_chunked(65536):
                        body += block
                        if len(body) > MAX_RESPONSE_BYTES:
                            raise HarvestError(f"{self.name}: response too large from {url}")
                    return bytes(body)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if last:
                    raise HarvestError(f"{self.name}: {type(exc).__name__} from {url}") from exc
                throttle.back_off(3 * 2**attempt)
        raise HarvestError(f"{self.name}: no response from {url}")
