import asyncio
from typing import List, Protocol, Tuple

import faiss
import numpy as np
from qdrant_client import AsyncQdrantClient, models

from app.config import settings

COLLECTION = "open_edu_vectors"


class VectorStore(Protocol):
    name: str
    is_persistent: bool

    async def initialize(self, dimension: int) -> None: ...
    async def add(self, ids: List[int], vectors: np.ndarray) -> None: ...
    async def remove(self, ids: List[int]) -> None: ...
    async def search(self, vector: np.ndarray, k: int) -> List[Tuple[int, float]]: ...
    async def clear(self) -> None: ...
    async def count(self) -> int: ...
    async def close(self) -> None: ...


class FaissStore:
    """In-memory index for development, filled from the database at startup.

    ponytail: one copy per process, so run a single worker; use Qdrant for more.
    """

    name = "faiss"
    is_persistent = False

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._dimension = 0
        self._index = None

    async def initialize(self, dimension: int) -> None:
        self._dimension = dimension
        self._index = faiss.IndexIDMap2(faiss.IndexFlatIP(dimension))

    async def add(self, ids: List[int], vectors: np.ndarray) -> None:
        if ids:
            async with self._lock:
                id_array = np.asarray(ids, dtype=np.int64)
                self._index.remove_ids(id_array)
                self._index.add_with_ids(np.asarray(vectors, dtype=np.float32), id_array)

    async def remove(self, ids: List[int]) -> None:
        if ids:
            async with self._lock:
                self._index.remove_ids(np.asarray(ids, dtype=np.int64))

    async def search(self, vector: np.ndarray, k: int) -> List[Tuple[int, float]]:
        async with self._lock:
            scores, ids = self._index.search(np.asarray([vector], dtype=np.float32), k)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if i != -1]

    async def clear(self) -> None:
        async with self._lock:
            self._index.reset()

    async def count(self) -> int:
        return self._index.ntotal

    async def close(self) -> None:
        pass


class QdrantStore:
    name = "qdrant"
    is_persistent = True

    def __init__(self) -> None:
        self._client = AsyncQdrantClient(
            url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=10
        )
        self._dimension = 0

    async def initialize(self, dimension: int) -> None:
        self._dimension = dimension
        if not await self._client.collection_exists(COLLECTION):
            try:
                await self._create()
            except Exception:
                # Another worker may have created it first.
                if not await self._client.collection_exists(COLLECTION):
                    raise
        info = await self._client.get_collection(COLLECTION)
        size = info.config.params.vectors.size
        if size != dimension:
            raise RuntimeError(
                f"Qdrant collection has {size} dimensions but the model has {dimension}. "
                "Delete the collection, restart, and rebuild the index."
            )

    async def _create(self) -> None:
        await self._client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(
                size=self._dimension, distance=models.Distance.COSINE
            ),
        )

    async def add(self, ids: List[int], vectors: np.ndarray) -> None:
        if ids:
            points = [
                models.PointStruct(id=i, vector=v.tolist(), payload={})
                for i, v in zip(ids, vectors)
            ]
            await self._client.upsert(COLLECTION, points=points, wait=True)

    async def remove(self, ids: List[int]) -> None:
        if ids:
            await self._client.delete(
                COLLECTION, points_selector=models.PointIdsList(points=ids), wait=True
            )

    async def search(self, vector: np.ndarray, k: int) -> List[Tuple[int, float]]:
        result = await self._client.query_points(COLLECTION, query=vector.tolist(), limit=k)
        return [(int(point.id), float(point.score)) for point in result.points]

    async def clear(self) -> None:
        await self._client.delete_collection(COLLECTION)
        await self._create()

    async def count(self) -> int:
        return (await self._client.count(COLLECTION)).count

    async def close(self) -> None:
        await self._client.close()


vector_store: VectorStore = QdrantStore() if settings.vector_db_type == "qdrant" else FaissStore()
