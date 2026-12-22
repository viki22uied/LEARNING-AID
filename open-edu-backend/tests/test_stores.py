import numpy as np
import pytest
from fakeredis.aioredis import FakeRedis
from qdrant_client import AsyncQdrantClient

from app.core.cache import Cache
from app.services.ml.vector_store import FaissStore, QdrantStore


@pytest.mark.parametrize("kind", [FaissStore, QdrantStore])
async def test_vector_stores_behave_the_same(kind):
    store = kind()
    if kind is QdrantStore:
        store._client = AsyncQdrantClient(":memory:")
    await store.initialize(2)
    await store.add([7, 9], np.array([[1, 0], [0, 1]], dtype=np.float32))
    await store.add([7], np.array([[1, 0]], dtype=np.float32))  # replaces, does not duplicate
    assert await store.count() == 2
    results = await store.search(np.array([1, 0], dtype=np.float32), 5)
    assert results[0] == (7, pytest.approx(1.0))
    await store.remove([7])
    assert [i for i, _ in await store.search(np.array([1, 0], dtype=np.float32), 5)] == [9]
    await store.clear()
    assert await store.count() == 0
    await store.close()


async def test_redis_cache_and_rate_limit():
    cache = Cache()
    cache._redis = FakeRedis()
    await cache.set("a", "1")
    assert await cache.get("a") == b"1"
    assert [await cache.hit("x"), await cache.hit("x")] == [1, 2]
    assert await cache.clear() == 1  # rate limit counters stay
    assert await cache.get("a") is None
    assert await cache.hit("x") == 3


async def test_a_dead_redis_does_not_break_requests():
    from redis.asyncio import Redis

    cache = Cache()
    cache._redis = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    assert await cache.get("a") is None
    await cache.set("a", "1")
    assert await cache.hit("x") == 1
    assert await cache.status() == "unavailable"


async def test_queries_encoded_together_match_and_fail_alone():
    import asyncio

    from app.services.ml.embeddings import EmbeddingsService

    service, sizes = EmbeddingsService(), []

    def encode(texts):
        sizes.append(len(texts))
        if "bad" in texts:
            raise RuntimeError("model failed")
        return np.array([[float(text)] for text in texts])

    service.encode = encode
    got = await asyncio.gather(*[service.embed_query(str(i)) for i in range(50)])
    assert [v[0] for v in got] == list(range(50)) and sizes == [32, 18]
    with pytest.raises(RuntimeError):
        await service.embed_query("bad")
    assert (await service.embed_query("7"))[0] == 7
