import pytest

SEARCH = "/api/v1/resources/search"


def titles(response):
    assert response.status_code == 200, response.text
    return [r["title"] for r in response.json()["results"]]


@pytest.mark.parametrize(
    "query,expected",
    [
        ("how do leaves make food from light", "Photosynthesis"),
        ("deep learning", "Neural Networks"),
        ("overthrow of the king of France", "The French Revolution"),
    ],
)
def test_finds_by_meaning_not_keywords(client, query, expected):
    assert titles(client.post(SEARCH, json={"query": query}))[0] == expected


@pytest.mark.parametrize(
    "license_type,matches",
    [("CC-BY", True), ("CC-BY-4.0", True), ("CC-BY-SA", False), ("Public Domain", False)],
)
def test_license_filter(client, license_type, matches):
    body = {"query": "neural networks", "filters": {"license_types": [license_type]}}
    assert ("Neural Networks" in titles(client.post(SEARCH, json=body))) is matches


def test_unrelated_query_finds_nothing(client):
    assert titles(client.post(SEARCH, json={"query": "zxqv blorptang"})) == []


@pytest.mark.parametrize("body", [{}, {"query": "   "}, {"query": "x" * 1001}])
def test_rejects_bad_queries(client, body):
    assert client.post(SEARCH, json=body).status_code == 422


def test_list_filter_get_and_missing(client):
    listed = client.get("/api/v1/resources/", params={"limit": 10, "resource_type": "document"})
    assert [r["title"] for r in listed.json()] == ["The French Revolution"]
    one = client.get(f"/api/v1/resources/{listed.json()[0]['id']}")
    assert one.json()["license"]["attribution"] == "arXiv via arXiv"
    missing = "/api/v1/resources/00000000-0000-0000-0000-000000000000"
    assert client.get(missing).status_code == 404
    assert client.get("/api/v1/resources/abc").status_code == 422


def test_rebuild_restores_a_lost_index(client, admin):
    from app.services.ml.vector_store import vector_store

    client.portal.call(vector_store.clear)
    client.post("/api/v1/admin/cache/clear", headers=admin)
    assert titles(client.post(SEARCH, json={"query": "photosynthesis"})) == []
    rebuilt = client.post("/api/v1/admin/index/rebuild", headers=admin)
    assert rebuilt.json()["vectors_indexed"] == 3
    assert titles(client.post(SEARCH, json={"query": "photosynthesis"}))[0] == "Photosynthesis"


def test_saving_again_updates_instead_of_duplicating(client, admin):
    from tests.conftest import _seed

    client.portal.call(_seed)
    stats = client.get("/api/v1/admin/stats", headers=admin).json()
    assert (stats["resources"], stats["passages"], stats["vectors"]) == (3, 3, 3)
