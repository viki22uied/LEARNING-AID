"""Save harvested resources and keep the vector store in step with the database."""

import re
from typing import List, Tuple

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.models import Resource, TextChunk
from app.services.harvester.base import HarvestedResource
from app.services.ml.embeddings import embeddings_service
from app.services.ml.vector_store import vector_store

MAX_CHUNKS = 40
BATCH = 500

SUBJECT_WORDS = {
    "mathematics": "math|mathematics|algebra|calculus|geometry|statistics|probability|theorem",
    "physics": "physics|mechanics|thermodynamics|quantum|relativity|optics",
    "chemistry": "chemistry|chemical|molecule|molecular|organic",
    "biology": "biology|genetics|evolution|ecology|cell|cells|organism|photosynthesis",
    "computer_science": "computer|computing|programming|algorithm|algorithms|software|neural",
    "history": "history|historical|ancient|medieval|empire",
    "economics": "economics|economic|market|markets|finance|trade",
    "psychology": "psychology|cognitive|behavior|behaviour|mental",
    "philosophy": "philosophy|ethics|metaphysics|epistemology",
    "literature": "literature|poetry|novel|fiction",
}
SUBJECT_PATTERNS = {k: re.compile(rf"\b({v})\b", re.I) for k, v in SUBJECT_WORDS.items()}


def split_text(text: str, size: int) -> List[str]:
    """Split on sentence ends into passages of at most `size` characters."""
    passages: List[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        while len(sentence) > size:
            if current:
                passages.append(current)
                current = ""
            passages.append(sentence[:size])
            sentence = sentence[size:]
        if current and len(current) + len(sentence) + 1 > size:
            passages.append(current)
            current = ""
        current = f"{current} {sentence}".strip()
    if current:
        passages.append(current)
    return passages


def subject_areas(text: str) -> List[str]:
    counts = {name: len(p.findall(text[:5000])) for name, p in SUBJECT_PATTERNS.items()}
    ranked = sorted(((n, c) for n, c in counts.items() if c), key=lambda pair: -pair[1])
    return [name for name, _ in ranked[:3]]


def difficulty(text: str) -> str:
    """Flesch-Kincaid style estimate from sentence length and word length."""
    words = re.findall(r"[A-Za-z]+", text[:10_000])
    sentences = max(1, len(re.findall(r"[.!?](?:\s|$)", text[:10_000])))
    if len(words) < 30:
        return "intermediate"
    syllables = sum(max(1, len(re.findall(r"[aeiouy]+", w.lower()))) for w in words)
    grade = 0.39 * len(words) / sentences + 11.8 * syllables / len(words) - 15.59
    return "beginner" if grade < 9 else "intermediate" if grade < 14 else "advanced"


async def save_resource(db: AsyncSession, item: HarvestedResource) -> Resource:
    """Insert or refresh a resource, its passages and their vectors."""
    passages = split_text(f"{item.title}. {item.text}", settings.max_chunk_size)[:MAX_CHUNKS]
    vectors = await embeddings_service.embed(passages)

    resource = await db.scalar(select(Resource).where(Resource.url == item.url))
    old_ids: List[int] = []
    if resource is None:
        resource = Resource(url=item.url)
        db.add(resource)
    else:
        old_ids = list(
            await db.scalars(select(TextChunk.id).where(TextChunk.resource_id == resource.id))
        )
        await db.execute(delete(TextChunk).where(TextChunk.resource_id == resource.id))
    resource.title = item.title[:500]
    resource.type = item.type
    resource.description = item.description
    resource.license_type = item.license_type
    resource.license_url = item.license_url
    resource.source_platform = item.source_platform
    resource.authors = item.authors[:50]
    resource.tags = item.tags[:15]
    resource.subject_areas = subject_areas(f"{item.title} {' '.join(item.tags)} {item.text}")
    resource.difficulty_level = difficulty(item.text)
    resource.language = item.language[:10]
    resource.published_at = item.published_at
    await db.flush()

    chunks = [
        TextChunk(
            resource_id=resource.id,
            chunk_index=index,
            chunk_text=passage,
            embedding=vector.tobytes(),
            embedding_model=embeddings_service.model_name,
        )
        for index, (passage, vector) in enumerate(zip(passages, vectors))
    ]
    db.add_all(chunks)
    await db.commit()
    await vector_store.remove(old_ids)
    await vector_store.add([chunk.id for chunk in chunks], vectors)
    return resource


async def rebuild_index(db: AsyncSession) -> int:
    """Refill the vector store from the database, re-embedding if the model changed."""
    await vector_store.clear()
    total, last_id = 0, 0
    while True:
        rows: List[Tuple[int, str, bytes, str]] = (
            await db.execute(
                select(
                    TextChunk.id,
                    TextChunk.chunk_text,
                    TextChunk.embedding,
                    TextChunk.embedding_model,
                )
                .where(TextChunk.id > last_id)
                .order_by(TextChunk.id)
                .limit(BATCH)
            )
        ).all()
        if not rows:
            return total
        if all(row.embedding_model == embeddings_service.model_name for row in rows):
            vectors = np.stack([np.frombuffer(row.embedding, dtype=np.float32) for row in rows])
        else:
            vectors = await embeddings_service.embed([row.chunk_text for row in rows])
            for row, vector in zip(rows, vectors):
                chunk = await db.get(TextChunk, row.id)
                chunk.embedding = vector.tobytes()
                chunk.embedding_model = embeddings_service.model_name
            await db.commit()
        await vector_store.add([row.id for row in rows], vectors)
        total += len(rows)
        last_id = rows[-1].id
