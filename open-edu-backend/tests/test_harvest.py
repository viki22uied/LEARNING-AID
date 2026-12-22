import json
import time

import pytest

from app.services.content import extract_pdf, html_to_text
from app.services.harvester.arxiv import ArxivHarvester, parse_cc_license
from app.services.harvester.base import Harvester, HarvestError
from app.services.harvester.mediawiki import MediaWikiHarvester
from app.services.harvester.mit_ocw import MitOcwHarvester
from app.services.harvester.openstax import OpenStaxHarvester, rank_books
from app.services.indexer import difficulty, split_text


def fake_fetch(monkeypatch, responses):
    async def fetch(self, url, params=None):
        for part, body in responses.items():
            if part in url + json.dumps(params or {}):
                return body if isinstance(body, bytes) else json.dumps(body).encode()
        raise HarvestError("HTTP 404")

    monkeypatch.setattr(Harvester, "fetch", fetch)


async def collect(harvester, subject="algebra", limit=5):
    return [item async for item in harvester.search(subject, limit)]


@pytest.mark.parametrize(
    "url,expected",
    [
        ("http://creativecommons.org/licenses/by/4.0/", "CC-BY-4.0"),
        ("https://creativecommons.org/licenses/by-nc-sa/3.0/", "CC-BY-NC-SA-3.0"),
        ("http://creativecommons.org/publicdomain/zero/1.0/", "CC0-1.0"),
        ("http://arxiv.org/licenses/nonexclusive-distrib/1.0/", None),
        ("", None),
    ],
)
def test_licenses(url, expected):
    parsed = parse_cc_license(url)
    assert (parsed and parsed[0]) == expected


async def test_arxiv_keeps_only_openly_licensed_papers(monkeypatch):
    entry = (
        "<entry><id>http://arxiv.org/abs/{0}v1</id><title>Paper {0}</title><summary>About it."
        "</summary><published>2024-01-01T00:00:00Z</published><author><name>A</name></author>"
        '<category term="math.RA"/></entry>'
    )
    feed = (
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        + entry.format("2401.1")
        + entry.format("2401.2")
    )
    record = '<r xmlns="x"><license>{}</license></r>'
    fake_fetch(
        monkeypatch,
        {
            "/api/query": (feed + "</feed>").encode(),
            "arXiv.org:2401.1": record.format(
                "http://creativecommons.org/licenses/by/4.0/"
            ).encode(),
            "arXiv.org:2401.2": record.format("http://arxiv.org/licenses/nonexclusive").encode(),
        },
    )
    items = await collect(ArxivHarvester())
    assert [(i.title, i.license_type) for i in items] == [("Paper 2401.1", "CC-BY-4.0")]
    assert items[0].text == "About it."  # the PDF was unavailable


async def test_mediawiki_skips_disambiguation_pages(monkeypatch):
    def page(title, **extra):
        found = {
            "title": title,
            "extract": "Long text. " * 50,
            "fullurl": f"https://en.wikipedia.org/wiki/{title}",
            "touched": "2026-01-01T00:00:00Z",
        }
        return {"query": {"pages": [{**found, **extra}]}}

    fake_fetch(
        monkeypatch,
        {
            '"list": "search"': {"query": {"search": [{"pageid": 1}, {"pageid": 2}]}},
            '"pageids": 1': page("Good"),
            '"pageids": 2': page("Bad", pageprops={"disambiguation": ""}),
        },
    )
    harvester = MediaWikiHarvester("wikipedia", "Wikipedia", "en.wikipedia.org", "article")
    assert [i.title for i in await collect(harvester)] == ["Good"]


async def test_mit_skips_unlicensed_items(monkeypatch):
    item = {"title": "A", "url": "https://ocw.mit.edu/a", "resource_type": "video"}
    results = [{**item, "license_cc": True}, {**item, "title": "B", "license_cc": False}]
    fake_fetch(monkeypatch, {"learning_resources_search": {"results": results}})
    assert [(i.title, i.type) for i in await collect(MitOcwHarvester())] == [("A", "video")]


async def test_openstax_uses_the_description_if_the_page_fails(monkeypatch):
    book = {
        "title": "College Algebra",
        "description": "<p>Learn <b>algebra</b></p>",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "book_state": "live",
        "book_subjects": [{"subject_name": "Math"}],
        "meta": {"html_url": "https://openstax.org/details/books/a", "locale": "en"},
    }
    fake_fetch(monkeypatch, {"/pages/": {"items": [book]}})
    items = await collect(OpenStaxHarvester())
    assert items[0].description == "Learn algebra"
    assert rank_books([book], "physics") == []


async def test_only_known_hosts_can_be_fetched():
    async with MitOcwHarvester() as harvester:
        for url in ("https://169.254.169.254/", "http://api.learn.mit.edu/", "file:///etc/passwd"):
            with pytest.raises(HarvestError, match="refusing"):
                await harvester.fetch(url)


def test_harvest_job_through_the_api(client, admin, monkeypatch):
    fake_fetch(monkeypatch, {})
    path = "/api/v1/admin/harvest"
    unknown = client.post(path, headers=admin, json={"source": "nope", "subjects": ["maths"]})
    assert unknown.status_code == 400
    body = {"source": "wikipedia", "subjects": ["mathematics", "physics"]}
    started = client.post(path, headers=admin, json=body)
    assert started.status_code == 202
    for _ in range(50):
        job = client.get(f"{path}/{started.json()['id']}", headers=admin).json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    # Every request failed, so the job must say so.
    assert job["status"] == "failed"
    assert len(job["errors"]) == 2


def test_text_helpers():
    text = "First sentence. " * 100 + "x" * 500
    parts = split_text(text, 200)
    assert max(map(len, parts)) <= 200
    assert "".join("".join(parts).split()) == "".join(text.split())
    assert html_to_text("<p>a</p><script>no</script>").startswith("a")
    assert difficulty("The cat sat. The dog ran. " * 20) == "beginner"


def test_pdf_text():
    import pymupdf

    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Hello from a PDF")
    assert extract_pdf(document.tobytes()) == "Hello from a PDF"


async def test_job_from_a_stopped_server_is_closed(client, admin):
    from datetime import timedelta

    from app.core.database import SessionLocal
    from app.core.models import HarvestJob, utcnow

    async def add():
        old = utcnow() - timedelta(minutes=6)
        async with SessionLocal() as db:
            job = HarvestJob(source="arxiv", subjects=["x"], status="running", updated_at=old)
            db.add(job)
            await db.commit()
            return job.id

    job = client.get(f"/api/v1/admin/harvest/{client.portal.call(add)}", headers=admin).json()
    assert job["status"] == "failed"
    assert job["created_at"].endswith("Z")
