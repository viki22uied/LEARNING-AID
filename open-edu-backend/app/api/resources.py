import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.core.models import Resource
from app.core.security import rate_limit
from app.models.schemas import (
    Difficulty,
    ResourceOut,
    ResourceType,
    SearchFilters,
    SearchRequest,
    SearchResponse,
)
from app.services.search import filter_conditions, resource_out, search

router = APIRouter(dependencies=[Depends(rate_limit("api", settings.rate_limit_per_minute))])


@router.get("/", response_model=List[ResourceOut])
async def list_resources(
    skip: int = Query(0, ge=0, le=100_000),
    limit: int = Query(10, ge=1, le=100),
    resource_type: Optional[ResourceType] = None,
    license_type: Optional[str] = Query(None, min_length=1, max_length=100),
    source_platform: Optional[str] = Query(None, max_length=100),
    language: Optional[str] = Query(None, max_length=10),
    difficulty_level: Optional[Difficulty] = None,
    db: AsyncSession = Depends(get_db),
):
    filters = SearchFilters(
        resource_types=[resource_type] if resource_type else None,
        license_types=[license_type] if license_type else None,
        source_platforms=[source_platform] if source_platform else None,
        languages=[language] if language else None,
        difficulty_levels=[difficulty_level] if difficulty_level else None,
    )
    rows = await db.scalars(
        select(Resource)
        .where(*filter_conditions(filters))
        .order_by(Resource.created_at.desc(), Resource.id)
        .offset(skip)
        .limit(limit)
    )
    return [resource_out(row) for row in rows]


@router.post("/search", response_model=SearchResponse)
async def search_resources(request: SearchRequest, db: AsyncSession = Depends(get_db)):
    return await search(db, request)


@router.get("/stats/overview")
async def overview(db: AsyncSession = Depends(get_db)):
    async def count_by(column):
        rows = await db.execute(select(column, func.count()).group_by(column))
        return {name: count for name, count in rows}

    return {
        "total_resources": await db.scalar(select(func.count(Resource.id))),
        "by_type": await count_by(Resource.type),
        "by_license": await count_by(Resource.license_type),
        "by_source": await count_by(Resource.source_platform),
    }


@router.get("/{resource_id}", response_model=ResourceOut)
async def get_resource(resource_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    resource = await db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(404, "Resource not found")
    return resource_out(resource)
