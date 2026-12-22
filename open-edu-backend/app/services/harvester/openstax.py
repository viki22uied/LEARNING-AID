import json
import logging
import re
from typing import AsyncIterator, List

from app.services.content import extract_article, html_to_text
from app.services.harvester.arxiv import parse_cc_license
from app.services.harvester.base import HarvestedResource, Harvester, HarvestError

logger = logging.getLogger(__name__)


def rank_books(books: List[dict], subject: str) -> List[dict]:
    """Books that mention every word of the subject, title matches first.

    The site's own search only matches titles, so match on the whole catalogue instead.
    """
    words = [word.rstrip("s") for word in re.findall(r"\w+", subject.lower())]
    scored = []
    for book in books:
        if not words or book.get("book_state") == "retired":
            continue
        title = book["title"].lower()
        subjects = " ".join(s["subject_name"] for s in book.get("book_subjects") or []).lower()
        everything = f"{title} {subjects} {(book.get('description') or '').lower()}"
        if all(word in everything for word in words):
            scored.append((sum(3 * (w in title) + (w in subjects) for w in words), book))
    return [book for _, book in sorted(scored, key=lambda pair: -pair[0])]


class OpenStaxHarvester(Harvester):
    name = "openstax"
    operator = "openstax"
    hosts = frozenset({"openstax.org"})

    async def search(self, subject: str, limit: int) -> AsyncIterator[HarvestedResource]:
        body = json.loads(
            await self.fetch(
                "https://openstax.org/apps/cms/api/v2/pages/",
                {
                    "type": "books.Book",
                    "limit": 250,
                    "fields": "title,description,license_url,book_state,book_subjects",
                },
            )
        )
        for book in rank_books(body.get("items", []), subject)[:limit]:
            license_info = parse_cc_license(book.get("license_url") or "")
            if license_info is None:
                continue
            url = book["meta"]["html_url"]
            description = html_to_text(book.get("description") or "")
            page_text = ""
            try:
                html = (await self.fetch(url)).decode("utf-8", "replace")
                page_text = extract_article(html, url)
            except HarvestError as exc:
                logger.warning("Using only the description of %s: %s", url, exc)
            yield HarvestedResource(
                title=book["title"],
                type="document",
                url=url,
                description=description[:500],
                text=f"{book['title']}\n{description}\n{page_text}",
                license_type=license_info[0],
                license_url=license_info[1],
                source_platform="OpenStax",
                authors=["OpenStax"],
                tags=[s["subject_name"] for s in book.get("book_subjects") or []],
                language=book["meta"].get("locale") or "en",
            )
