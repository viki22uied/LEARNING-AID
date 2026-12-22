import asyncio
import threading
from typing import List, Optional, Tuple

import numpy as np
from sentence_transformers import SentenceTransformer

from app.config import settings

MAX_QUERY_BATCH = 32


class EmbeddingsService:
    def __init__(self) -> None:
        self.model_name = settings.embeddings_model
        self.model = None
        self.dimension = 0
        self._lock = threading.Lock()
        self._waiting: List[Tuple[str, asyncio.Future]] = []
        self._drain: Optional[asyncio.Task] = None

    def load(self) -> None:
        self.model = SentenceTransformer(self.model_name, device="cpu")
        self.dimension = len(self.encode(["dimension check"])[0])

    def encode(self, texts: List[str]) -> np.ndarray:
        """Unit-length float32 vectors, so an inner product is a cosine similarity."""
        with self._lock:
            vectors = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)

    async def embed(self, texts: List[str]) -> np.ndarray:
        return await asyncio.to_thread(self.encode, texts)

    async def embed_query(self, text: str) -> np.ndarray:
        """Embed one query. Queries that arrive while the model is busy are encoded together."""
        future = asyncio.get_running_loop().create_future()
        self._waiting.append((text, future))
        if self._drain is None or self._drain.done():
            self._drain = asyncio.create_task(self._encode_waiting())
        return await future

    async def _encode_waiting(self) -> None:
        while self._waiting:
            batch = self._waiting[:MAX_QUERY_BATCH]
            del self._waiting[:MAX_QUERY_BATCH]
            try:
                results = list(await self.embed([text for text, _ in batch]))
            except Exception as exc:
                results = [exc] * len(batch)
            for (_, future), result in zip(batch, results):
                if future.done():  # the visitor left
                    continue
                if isinstance(result, Exception):
                    future.set_exception(result)
                else:
                    future.set_result(result)


embeddings_service = EmbeddingsService()
