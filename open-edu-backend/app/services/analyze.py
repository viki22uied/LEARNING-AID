import time
from dataclasses import asdict

from app.core.database import SessionLocal
from app.core.metrics import STT_SECONDS
from app.models.schemas import (
    AnalyzeResponse,
    ConceptOut,
    SearchFilters,
    SearchRequest,
    TranscriptOut,
)
from app.services.ml.concepts import concept_extractor
from app.services.ml.stt import Transcript, stt_service
from app.services.search import search


async def recommend(text: str, limit: int = 12):
    """Concepts in `text`, and the resources that match it."""
    concepts = await concept_extractor.extract(text)
    if not concepts:
        return [], []
    query = ", ".join(c.term for c in concepts[:5])[:1000]
    async with SessionLocal() as db:
        found = await search(
            db, SearchRequest(query=query, filters=SearchFilters(max_results=limit))
        )
    return [ConceptOut(**asdict(c)) for c in concepts], found.results


async def transcribe(data: bytes) -> Transcript:
    with STT_SECONDS.time():
        return await stt_service.transcribe(data)


async def analyze(data: bytes) -> AnalyzeResponse:
    started = time.perf_counter()
    transcript = await transcribe(data)
    concepts, resources = await recommend(transcript.text)
    return AnalyzeResponse(
        transcript=TranscriptOut(**asdict(transcript)),
        concepts=concepts,
        recommendations=resources,
        processing_time_ms=round((time.perf_counter() - started) * 1000),
    )
