import asyncio
import logging
import time
import uuid
from datetime import timedelta
from typing import List, Set

from sqlalchemy import update

from app.config import settings
from app.core.cache import cache
from app.core.database import SessionLocal
from app.core.metrics import HARVESTED
from app.core.models import HarvestJob, utcnow
from app.services.harvester import HARVESTERS
from app.services.indexer import save_resource

logger = logging.getLogger(__name__)
_tasks: Set[asyncio.Task] = set()
_slots = asyncio.Semaphore(settings.max_concurrent_harvests)


ABANDONED_AFTER = timedelta(minutes=5)


class TooManyJobs(Exception):
    pass


async def fail_abandoned_jobs() -> None:
    """Close jobs whose server stopped. A working job reports progress far more often."""
    async with SessionLocal() as db:
        await db.execute(
            update(HarvestJob)
            .where(
                HarvestJob.status.in_(("queued", "running")),
                HarvestJob.updated_at < utcnow() - ABANDONED_AFTER,
            )
            .values(
                status="failed",
                errors=["The server stopped during this job"],
                completed_at=utcnow(),
            )
        )
        await db.commit()


async def _heartbeat(job_id: uuid.UUID) -> None:
    while True:
        await asyncio.sleep(60)
        await _update(job_id, updated_at=utcnow())


async def start_harvest(source: str, subjects: List[str], max_per_subject: int) -> HarvestJob:
    if len(_tasks) >= settings.max_concurrent_harvests * 4:
        raise TooManyJobs
    job = HarvestJob(source=source, subjects=subjects, status="queued")
    async with SessionLocal() as db:
        db.add(job)
        await db.commit()
    task = asyncio.create_task(_run(job.id, source, subjects, max_per_subject))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return job


async def _update(job_id: uuid.UUID, **values) -> None:
    async with SessionLocal() as db:
        await db.execute(update(HarvestJob).where(HarvestJob.id == job_id).values(**values))
        await db.commit()


async def _run(job_id: uuid.UUID, source: str, subjects: List[str], limit: int) -> None:
    heartbeat = asyncio.create_task(_heartbeat(job_id))
    try:
        await _harvest(job_id, source, subjects, limit)
    finally:
        heartbeat.cancel()


async def _harvest(job_id: uuid.UUID, source: str, subjects: List[str], limit: int) -> None:
    async with _slots:
        started = time.monotonic()
        found = saved = 0
        errors: List[str] = []
        status = "failed"
        try:
            await _update(job_id, status="running")
            async with HARVESTERS[source]() as harvester:
                for subject in subjects:
                    try:
                        async for item in harvester.search(subject, limit):
                            found += 1
                            try:
                                async with SessionLocal() as db:
                                    await save_resource(db, item)
                                saved += 1
                                HARVESTED.labels(source).inc()
                            except Exception as exc:
                                logger.exception("Could not save %s", item.url)
                                errors.append(f"{item.url}: {type(exc).__name__}")
                            await _update(job_id, resources_found=found, resources_saved=saved)
                    except Exception as exc:
                        logger.warning("Harvest of %r from %s failed: %s", subject, source, exc)
                        errors.append(f"{subject}: {exc}"[:300])
            # Finding nothing is a valid result; saving nothing because of errors is not.
            status = "failed" if errors and not saved else "completed"
            if saved:
                await cache.clear()
        except asyncio.CancelledError:
            errors.append("Interrupted by a server shutdown")
            raise
        except Exception as exc:
            logger.exception("Harvest job %s failed", job_id)
            errors.append(type(exc).__name__)
        finally:
            await _update(
                job_id,
                status=status,
                resources_found=found,
                resources_saved=saved,
                errors=errors[:50],
                duration_seconds=round(time.monotonic() - started, 1),
                completed_at=utcnow(),
            )


async def stop_harvests() -> None:
    for task in list(_tasks):
        task.cancel()
    await asyncio.gather(*_tasks, return_exceptions=True)
