import hashlib
import time
from typing import List

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache
from app.core.metrics import SEARCH_SECONDS
from app.core.models import Resource, TextChunk
from app.models.schemas import (
    License,
    ResourceOut,
    SearchFilters,
    SearchHit,
    SearchRequest,
    SearchResponse,
)
from app.services.ml.embeddings import embeddings_service
from app.services.ml.vector_store import vector_store

MIN_SIMILARITY = 0.25
MAX_CANDIDATES = 2000


def license_condition(names: List[str]):
    """'CC-BY' matches CC-BY-4.0 but not CC-BY-SA-4.0. Old name 'Public Domain' means CC0."""
    conditions = []
    for name in names:
        name = "CC0" if name.lower() == "public domain" else name
        conditions.append(Resource.license_type == name)
        if not name[-1:].isdigit() or name == "CC0":
            conditions += [
                Resource.license_type.startswith(f"{name}-{digit}", autoescape=True)
                for digit in range(1, 5)
            ]
    return or_(*conditions)


def filter_conditions(filters: SearchFilters) -> list:
    conditions = []
    if filters.license_types:
        conditions.append(license_condition(filters.license_types))
    if filters.resource_types:
        conditions.append(Resource.type.in_(filters.resource_types))
    if filters.difficulty_levels:
        conditions.append(Resource.difficulty_level.in_(filters.difficulty_levels))
    if filters.languages:
        conditions.append(Resource.language.in_(filters.languages))
    if filters.source_platforms:
        conditions.append(Resource.source_platform.in_(filters.source_platforms))
    return conditions


def resource_out(resource: Resource) -> ResourceOut:
    return ResourceOut(
        id=resource.id,
        title=resource.title,
        type=resource.type,
        url=resource.url,
        description=resource.description,
        license=License(
            type=resource.license_type,
            url=resource.license_url,
            attribution=f"{', '.join(resource.authors[:5]) or resource.source_platform}"
            f" via {resource.source_platform}",
        ),
        source=resource.source_platform,
        authors=resource.authors,
        tags=resource.tags,
        subject_areas=resource.subject_areas,
        difficulty_level=resource.difficulty_level,
        language=resource.language,
        published_at=resource.published_at,
        created_at=resource.created_at,
        updated_at=resource.updated_at,
    )


async def _search(db: AsyncSession, request: SearchRequest) -> List[SearchHit]:
    vector = await embeddings_service.embed_query(request.query)
    conditions = filter_conditions(request.filters)
    wanted = request.filters.max_results
    candidates = max(50, wanted * 5)
    while True:
        # Filters live in the database, so widen the vector search until enough results pass.
        matches = await vector_store.search(vector, candidates)
        scores = {i: score for i, score in matches if score >= MIN_SIMILARITY}
        best = {}
        if scores:
            rows = await db.execute(
                select(TextChunk.id, TextChunk.resource_id)
                .join(Resource, TextChunk.resource_id == Resource.id)
                .where(TextChunk.id.in_(scores), *conditions)
            )
            for chunk_id, resource_id in rows:
                if resource_id not in best or scores[chunk_id] > scores[best[resource_id]]:
                    best[resource_id] = chunk_id
        exhausted = len(matches) < candidates or len(scores) < len(matches)
        if len(best) >= wanted or exhausted or candidates >= MAX_CANDIDATES:
            break
        candidates = min(candidates * 4, MAX_CANDIDATES)
    top = sorted(best.values(), key=scores.get, reverse=True)[:wanted]
    if not top:
        return []
    rows = await db.execute(
        select(TextChunk.id, TextChunk.chunk_text, Resource)
        .join(Resource, TextChunk.resource_id == Resource.id)
        .where(TextChunk.id.in_(top))
    )
    return [
        SearchHit(
            **resource_out(resource).model_dump(),
            relevance_score=round(min(scores[chunk_id], 1.0), 4),
            snippet=text[:300],
        )
        for chunk_id, text, resource in sorted(rows, key=lambda row: -scores[row[0]])
    ]


async def search(db: AsyncSession, request: SearchRequest) -> SearchResponse:
    started = time.perf_counter()
    key = "search:" + hashlib.sha256(request.model_dump_json().encode()).hexdigest()
    cached = await cache.get(key)
    if cached:
        response = SearchResponse.model_validate_json(cached)
        response.cached = True
    else:
        with SEARCH_SECONDS.time():
            hits = await _search(db, request)
        response = SearchResponse(
            query=request.query, results=hits, total_results=len(hits), processing_time_ms=0
        )
        await cache.set(key, response.model_dump_json())
    response.processing_time_ms = round((time.perf_counter() - started) * 1000)
    return response
