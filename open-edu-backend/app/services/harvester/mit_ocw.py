import json
from datetime import datetime
from typing import AsyncIterator

from app.services.content import html_to_text
from app.services.harvester.base import HarvestedResource, Harvester


class MitOcwHarvester(Harvester):
    name = "mit_ocw"
    operator = "mit"
    hosts = frozenset({"api.learn.mit.edu"})

    async def search(self, subject: str, limit: int) -> AsyncIterator[HarvestedResource]:
        body = json.loads(
            await self.fetch(
                "https://api.learn.mit.edu/api/v1/learning_resources_search/",
                {"q": subject, "platform": "ocw", "limit": limit},
            )
        )
        for item in body.get("results", []):
            url = item.get("url") or ""
            if not item.get("license_cc") or not url.startswith("https://ocw.mit.edu/"):
                continue
            description = html_to_text(
                item.get("full_description") or item.get("description") or ""
            )
            topics = [topic["name"] for topic in item.get("topics") or []]
            modified = item.get("last_modified")
            kind = item.get("resource_type")
            yield HarvestedResource(
                title=item["title"],
                type=kind if kind in ("course", "video") else "document",
                url=url,
                description=description[:500],
                text=f"{item['title']}\n{description}\n{', '.join(topics)}",
                license_type="CC-BY-NC-SA-4.0",
                license_url="https://creativecommons.org/licenses/by-nc-sa/4.0/",
                source_platform="MIT OpenCourseWare",
                authors=["MIT OpenCourseWare"],
                tags=topics,
                published_at=(
                    datetime.fromisoformat(modified.replace("Z", "+00:00")) if modified else None
                ),
            )
