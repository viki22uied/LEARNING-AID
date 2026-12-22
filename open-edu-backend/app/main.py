import asyncio
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    generate_latest,
    multiprocess,
)

from app.api import admin, analyze, resources, websocket
from app.config import settings
from app.core.cache import cache
from app.core.database import SessionLocal, engine, ping_database
from app.core.metrics import REQUEST_SECONDS, REQUESTS
from app.services.harvest import stop_harvests
from app.services.indexer import rebuild_index
from app.services.ml.concepts import concept_extractor
from app.services.ml.embeddings import embeddings_service
from app.services.ml.stt import stt_service
from app.services.ml.vector_store import vector_store
from app.utils.logging import setup_logging

VERSION = "1.0.0"
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.environment == "production" and settings.admin_api_key is None:
        raise RuntimeError("Set ADMIN_API_KEY before running in production")
    try:
        await ping_database()
    except Exception as exc:
        raise RuntimeError(
            "The database is unreachable or not set up. Check DATABASE_URL, then run "
            "'alembic upgrade head'."
        ) from exc
    await asyncio.to_thread(embeddings_service.load)
    await asyncio.gather(
        asyncio.to_thread(stt_service.load), asyncio.to_thread(concept_extractor.load)
    )
    await vector_store.initialize(embeddings_service.dimension)
    if not vector_store.is_persistent:
        async with SessionLocal() as db:
            await rebuild_index(db)
    logger.info("Ready", extra={"vector_store": vector_store.name})
    yield
    await stop_harvests()
    await vector_store.close()
    await cache.close()
    await engine.dispose()


app = FastAPI(
    title="Open Educational Resources Recommendation Backend",
    description="Real-time recommendations of openly licensed learning materials.",
    version=VERSION,
    lifespan=lifespan,
)


class BodyLimit:
    """Refuse oversized request bodies before they are written to memory or disk."""

    def __init__(self, inner) -> None:
        self.inner = inner

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        uploads = scope["path"].rstrip("/").endswith("/analyze")
        limit = settings.max_file_bytes + 65536 if uploads else 65536
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            response = JSONResponse({"detail": "The request is too large"}, 413)
            return await response(scope, receive, send)
        received = 0

        async def limited():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            # A chunked upload has no declared length: cut it off once it passes the limit.
            return message if received <= limit else {"type": "http.disconnect"}

        await self.inner(scope, limited, send)


@app.middleware("http")
async def observe(request: Request, call_next):
    request_id = uuid.uuid4().hex
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error")
        response = JSONResponse({"detail": "Internal server error"}, 500)
    elapsed = time.perf_counter() - started
    route = getattr(request.scope.get("route"), "path", "unmatched")
    REQUESTS.labels(request.method, route, response.status_code).inc()
    REQUEST_SECONDS.labels(route).observe(elapsed)
    logger.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": round(elapsed * 1000, 1),
        },
    )
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


app.add_middleware(BodyLimit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(websocket.router, prefix="/api/v1", tags=["websocket"])
app.include_router(analyze.router, prefix="/api/v1", tags=["analyze"])
app.include_router(resources.router, prefix="/api/v1/resources", tags=["resources"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])


@app.get("/", tags=["health"])
async def root():
    return {"name": app.title, "version": VERSION, "docs": "/docs"}


@app.get("/health", tags=["health"])
async def health():
    """Liveness: the process is up and answering."""
    return {"status": "ok"}


@app.get("/api/v1/status", tags=["health"])
async def status():
    """Readiness: checks each dependency now. 503 if a required one is down."""

    async def check(operation) -> str:
        try:
            await asyncio.wait_for(operation, 5)
            return "connected"
        except Exception as exc:
            logger.warning("Status check failed: %r", exc)
            return "unavailable"

    database, vectors, cache_status = await asyncio.gather(
        check(ping_database()), check(vector_store.count()), cache.status()
    )
    healthy = database == vectors == "connected"
    return JSONResponse(
        {
            "status": "ok" if healthy else "unavailable",
            "services": {
                "database": database,
                "vector_db": vectors,
                "vector_db_type": vector_store.name,
                "cache": cache_status,
            },
        },
        200 if healthy else 503,
    )


@app.get("/metrics", tags=["health"])
async def metrics():
    registry = REGISTRY
    if "PROMETHEUS_MULTIPROC_DIR" in os.environ:  # several gunicorn workers
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
