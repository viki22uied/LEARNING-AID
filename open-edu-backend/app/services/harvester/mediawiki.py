import json
from datetime import datetime
from typing import AsyncIterator

from app.services.content import clean_text
from app.services.harvester.base import HarvestedResource, Harvester, HarvestError


class MediaWikiHarvester(Harvester):
    operator = "wikimedia"
    delay_seconds = 1.0

    def __init__(self, name: str, platform: str, host: str, resource_type: str) -> None:
        super().__init__()
        self.name = name
        self.platform = platform
        self.hosts = frozenset({host})
        self.api = f"https://{host}/w/api.php"
        self.resource_type = resource_type

    async def _query(self, **params) -> dict:
        body = json.loads(
            await self.fetch(
                self.api, {"action": "query", "format": "json", "formatversion": 2, **params}
            )
        )
        if "error" in body:
            raise HarvestError(f"{self.name}: {body['error'].get('info', 'API error')}")
        return body.get("query", {})

    async def search(self, subject: str, limit: int) -> AsyncIterator[HarvestedResource]:
        found = await self._query(list="search", srsearch=subject, srlimit=limit, srnamespace=0)
        for hit in found.get("search", []):
            # Full-text extracts are limited to one page per request.
            result = await self._query(
                pageids=hit["pageid"],
                prop="extracts|info|categories|pageprops",
                ppprop="disambiguation",
                explaintext=1,
                exsectionformat="plain",
                inprop="url",
                clshow="!hidden",
                cllimit=8,
            )
            page = result["pages"][0]
            text = clean_text(page.get("extract", ""))
            if len(text) < 200 or "disambiguation" in page.get("pageprops", {}):
                continue
            yield HarvestedResource(
                title=page["title"],
                type=self.resource_type,
                url=page["fullurl"],
                description=text.split("\n")[0][:500],
                text=text,
                license_type="CC-BY-SA-4.0",
                license_url="https://creativecommons.org/licenses/by-sa/4.0/",
                source_platform=self.platform,
                authors=[f"{self.platform} contributors"],
                tags=[c["title"].split(":", 1)[1] for c in page.get("categories", [])],
                published_at=datetime.fromisoformat(page["touched"].replace("Z", "+00:00")),
            )
