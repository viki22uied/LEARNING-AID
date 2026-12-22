import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache
from app.core.database import get_db
from app.core.models import HarvestJob, Resource, TextChunk
from app.core.security import rate_limit, require_admin
from app.models.schemas import HarvestJobOut, HarvestRequest
from app.services.harvest import TooManyJobs, fail_abandoned_jobs, start_harvest
from app.services.harvester import HARVESTERS
from app.services.indexer import rebuild_index
from app.services.ml.embeddings import embeddings_service
from app.services.ml.vector_store import vector_store

# The limit comes first so that it also slows down guessing the key.
router = APIRouter(dependencies=[Depends(rate_limit("admin", 60)), Depends(require_admin)])


@router.post("/harvest", response_model=HarvestJobOut, status_code=202)
async def harvest(request: HarvestRequest):
    """Start a harvest in the background and return the job to follow."""
    if request.source not in HARVESTERS:
        raise HTTPException(400, f"Unknown source. Use one of: {', '.join(HARVESTERS)}")
    try:
        return await start_harvest(request.source, request.subjects, request.max_per_subject)
    except TooManyJobs:
        raise HTTPException(429, "Too many harvests are waiting") from None


@router.get("/harvest", response_model=List[HarvestJobOut])
async def list_jobs(limit: int = Query(20, ge=1, le=100), db: AsyncSession = Depends(get_db)):
    await fail_abandoned_jobs()
    return list(
        await db.scalars(select(HarvestJob).order_by(HarvestJob.created_at.desc()).limit(limit))
    )


@router.get("/harvest/{job_id}", response_model=HarvestJobOut)
async def get_job(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    await fail_abandoned_jobs()
    job = await db.get(HarvestJob, job_id)
    if job is None:
        raise HTTPException(404, "Harvest job not found")
    return job


@router.get("/stats")
async def stats(db: AsyncSession = Depends(get_db)):
    jobs = await db.execute(select(HarvestJob.status, func.count()).group_by(HarvestJob.status))
    return {
        "resources": await db.scalar(select(func.count(Resource.id))),
        "passages": await db.scalar(select(func.count(TextChunk.id))),
        "vectors": await vector_store.count(),
        "vector_store": vector_store.name,
        "embeddings_model": embeddings_service.model_name,
        "harvest_jobs": {status: count for status, count in jobs},
        "cache": await cache.status(),
    }


@router.post("/index/rebuild")
async def rebuild(db: AsyncSession = Depends(get_db)):
    indexed = await rebuild_index(db)
    await _clear_cache()
    return {"vectors_indexed": indexed}


@router.post("/cache/clear")
async def clear_cache():
    return {"entries_cleared": await _clear_cache()}


async def _clear_cache() -> int:
    try:
        return await cache.clear()
    except (RedisError, OSError):
        raise HTTPException(503, "Redis is unavailable, the cache was not cleared") from None
