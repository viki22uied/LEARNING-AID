import pytest
from starlette.websockets import WebSocketDisconnect

ADMIN_ROUTES = [
    ("GET", "/api/v1/admin/stats"),
    ("GET", "/api/v1/admin/harvest"),
    ("POST", "/api/v1/admin/harvest"),
    ("POST", "/api/v1/admin/index/rebuild"),
    ("POST", "/api/v1/admin/cache/clear"),
]


@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
@pytest.mark.parametrize("key", [None, "", "wrong", "\u00e9"])
def test_admin_needs_the_key(client, method, path, key):
    headers = {} if key is None else {"X-Admin-API-Key": key.encode("latin-1")}
    assert client.request(method, path, headers=headers).status_code == 401


def test_admin_is_closed_when_no_key_is_set(client, admin, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "admin_api_key", None)
    assert client.get("/api/v1/admin/stats", headers=admin).status_code == 503


@pytest.mark.parametrize(
    "values",
    [{"admin_api_key": "short"}, {"admin_api_key": "your_admin_api_key_here_123"},
     {"cors_origins": ["*"]}],
)  # fmt: skip
def test_refuses_unsafe_settings(values):
    from app.config import Settings

    with pytest.raises(ValueError):
        Settings(**values)


def test_other_websites_are_not_allowed(client):
    allowed = client.get("/health", headers={"Origin": "http://localhost:3000"})
    refused = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in refused.headers
    with pytest.raises(WebSocketDisconnect):
        url = "/api/v1/recommendations/stream"
        with client.websocket_connect(url, headers={"Origin": "https://evil.example"}):
            pass


def test_rate_limit(client, monkeypatch):
    from app.core.cache import cache

    async def busy(_key):
        return 10**9

    monkeypatch.setattr(cache, "hit", busy)
    response = client.get("/api/v1/resources/")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"


async def test_rate_limit_counts_per_client(client):
    from app.core.cache import Cache

    counter = Cache()
    assert [await counter.hit("a"), await counter.hit("a"), await counter.hit("b")] == [1, 2, 1]


def test_health_status_and_metrics(client):
    assert client.get("/health").json() == {"status": "ok"}
    status = client.get("/api/v1/status")
    assert status.status_code == 200
    assert status.json()["services"]["database"] == "connected"
    metrics = client.get("/metrics")
    assert metrics.headers["content-type"].startswith("text/plain")
    assert "http_requests_total{" in metrics.text


def test_status_reports_a_dead_dependency(client, monkeypatch):
    from app.services.ml.vector_store import vector_store

    async def broken():
        raise ConnectionError

    monkeypatch.setattr(vector_store, "count", broken)
    response = client.get("/api/v1/status")
    assert response.status_code == 503
    assert response.json()["services"]["vector_db"] == "unavailable"
