import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import AsyncIterator, Optional, Tuple

from app.services.content import clean_text, extract_pdf
from app.services.harvester.base import HarvestedResource, Harvester, HarvestError

logger = logging.getLogger(__name__)
ATOM = "{http://www.w3.org/2005/Atom}"
CC_URL = re.compile(r"creativecommons\.org/(licenses|publicdomain)/([a-z-]+)/([\d.]+)")


def parse_cc_license(url: str) -> Optional[Tuple[str, str]]:
    """('CC-BY-4.0', url) for a Creative Commons URL, None for anything else."""
    match = CC_URL.search(url or "")
    if not match:
        return None
    kind, code, version = match.groups()
    name = "CC0-1.0" if kind == "publicdomain" else f"CC-{code.upper()}-{version}"
    return name, url.strip().replace("http://", "https://")


class ArxivHarvester(Harvester):
    name = "arxiv"
    operator = "arxiv"
    hosts = frozenset({"export.arxiv.org", "arxiv.org", "oaipmh.arxiv.org"})
    delay_seconds = 3.0  # arXiv asks for at most one request every three seconds

    async def _license(self, arxiv_id: str) -> Optional[Tuple[str, str]]:
        """The search feed has no licence field, so read it from the OAI-PMH record."""
        body = await self.fetch(
            "https://oaipmh.arxiv.org/oai",
            {
                "verb": "GetRecord",
                "metadataPrefix": "arXiv",
                "identifier": f"oai:arXiv.org:{arxiv_id}",
            },
        )
        for element in ET.fromstring(body).iter():
            if element.tag.endswith("}license"):
                return parse_cc_license(element.text or "")
        return None

    async def search(self, subject: str, limit: int) -> AsyncIterator[HarvestedResource]:
        phrase = re.sub(r'["\\]', " ", subject)
        now = datetime.now(timezone.utc)
        since, until = f"{now.year - 3}01010000", now.strftime("%Y%m%d%H%M")
        feed = ET.fromstring(
            await self.fetch(
                "https://export.arxiv.org/api/query",
                # Most papers, older ones above all, are not openly licensed. Look at recent
                # years and at more papers than are needed.
                {
                    "search_query": f'all:"{phrase}" AND submittedDate:[{since} TO {until}]',
                    "sortBy": "relevance",
                    "max_results": min(limit * 8, 200),
                },
            )
        )
        kept = 0
        for entry in feed.findall(f"{ATOM}entry"):
            if kept >= limit:
                return
            versioned = entry.findtext(f"{ATOM}id", "").split("/abs/")[-1]
            arxiv_id = re.sub(r"v\d+$", "", versioned)
            try:
                license_info = await self._license(arxiv_id)
            except (HarvestError, ET.ParseError) as exc:
                logger.warning("Skipping arXiv %s, licence unknown: %s", arxiv_id, exc)
                continue
            if license_info is None:
                continue
            abstract = clean_text(entry.findtext(f"{ATOM}summary", "")).replace("\n", " ")
            text = abstract
            try:
                pdf = await self.fetch(f"https://arxiv.org/pdf/{versioned}")
                text = f"{abstract}\n{extract_pdf(pdf)}"
            except Exception as exc:
                logger.warning("Using only the abstract of arXiv %s: %s", arxiv_id, exc)
            kept += 1
            yield HarvestedResource(
                title=" ".join(entry.findtext(f"{ATOM}title", "").split()),
                type="document",
                url=f"https://arxiv.org/abs/{arxiv_id}",
                description=abstract[:500],
                text=text,
                license_type=license_info[0],
                license_url=license_info[1],
                source_platform="arXiv",
                authors=[a.findtext(f"{ATOM}name", "") for a in entry.findall(f"{ATOM}author")],
                tags=[c.get("term") for c in entry.findall(f"{ATOM}category")],
                published_at=datetime.fromisoformat(
                    entry.findtext(f"{ATOM}published").replace("Z", "+00:00")
                ),
            )
