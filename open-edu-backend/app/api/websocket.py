import asyncio
import base64
import binascii
import json
import logging
from typing import Any

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from app.config import settings
from app.core.cache import cache
from app.core.database import SessionLocal
from app.core.metrics import WEBSOCKETS
from app.core.security import origin_allowed
from app.models.schemas import SearchRequest
from app.services.analyze import recommend
from app.services.ml.stt import SAMPLE_RATE, AudioError, stt_service
from app.services.search import search

logger = logging.getLogger(__name__)
router = APIRouter()

COMMIT_SAMPLES = 25 * SAMPLE_RATE
_open = 0


class AudioChunk(BaseModel):
    audio_data: str = ""
    format: str = Field("wav", max_length=10, pattern=r"^[a-z0-9]+$")
    is_final: bool = False


class AudioStream:
    """Audio received so far on one connection.

    WAV chunks are complete files and are decoded one by one. Browser recordings (WebM, Ogg)
    are one long file cut into pieces, so the pieces are joined before decoding.
    """

    def __init__(self) -> None:
        self.samples = np.zeros(0, dtype=np.float32)
        self.raw = bytearray()
        self.offset = 0  # samples already turned into final text
        self.text = ""

    def add(self, data: bytes, audio_format: str) -> None:
        if len(self.raw) + len(data) > settings.max_file_bytes:
            raise AudioError(f"The recording is larger than {settings.max_file_size_mb} MB.")
        if audio_format == "wav":
            self.samples = np.concatenate([self.samples, stt_service.decode(data)])
            if len(self.samples) > settings.max_audio_seconds * SAMPLE_RATE:
                raise AudioError("The recording is too long.")
        else:
            self.raw += data

    def transcribe(self, final: bool) -> dict:
        if self.raw:
            self.samples = stt_service.decode(bytes(self.raw))
        pending = self.samples[self.offset :]
        text, confidence = "", 0.0
        if len(pending) >= SAMPLE_RATE // 2:
            result = stt_service.transcribe_samples(pending)
            text, confidence = result.text, result.confidence
        full = f"{self.text} {text}".strip()
        if len(pending) >= COMMIT_SAMPLES:
            self.offset += len(pending)
            self.text = full
        return {"text": full, "confidence": confidence, "is_final": final}


class Session:
    def __init__(self, socket: WebSocket, client: str) -> None:
        self.socket = socket
        self.client = client
        self.send_lock = asyncio.Lock()
        self.stream = AudioStream()
        self.last_text = ""

    async def send(self, kind: str, data: Any) -> None:
        async with self.send_lock:
            await self.socket.send_json({"type": kind, "data": data})

    async def search(self, data: Any) -> None:
        if await cache.hit(f"api:{self.client}") > settings.rate_limit_per_minute:
            return await self.send("error", {"message": "Too many requests, slow down"})
        request = SearchRequest.model_validate(data)
        async with SessionLocal() as db:
            result = await search(db, request)
        await self.send("recommendations", result.model_dump(mode="json"))

    async def audio(self, data: Any) -> None:
        chunk = AudioChunk.model_validate(data)
        try:
            audio = base64.b64decode(chunk.audio_data, validate=True)
        except binascii.Error:
            raise AudioError("audio_data is not valid base64.") from None
        if audio:
            await asyncio.to_thread(self.stream.add, audio, chunk.format)
        try:
            transcript = await asyncio.to_thread(self.stream.transcribe, chunk.is_final)
        except AudioError:
            if chunk.is_final:
                raise
            return  # the first pieces of a recording can be too short to decode
        update = {"transcript": transcript, "concepts": [], "recommendations": []}
        if transcript["text"] and (chunk.is_final or transcript["text"] != self.last_text):
            self.last_text = transcript["text"]
            concepts, resources = await recommend(transcript["text"], limit=6)
            update["concepts"] = [c.model_dump() for c in concepts]
            update["recommendations"] = [r.model_dump(mode="json") for r in resources]
        await self.send("live_update", update)
        if chunk.is_final:
            self.stream, self.last_text = AudioStream(), ""

    async def handle(self, text: str) -> None:
        try:
            message = json.loads(text)
            kind = message.get("type") if isinstance(message, dict) else None
            if kind == "search":
                await self.search(message.get("data"))
            elif kind == "audio_chunk":
                await self.audio(message.get("data"))
            elif kind == "heartbeat":
                await self.send("heartbeat", {"status": "alive"})
            else:
                await self.send("error", {"message": "Unknown message type"})
        except json.JSONDecodeError:
            await self.send("error", {"message": "Invalid JSON"})
        except ValidationError as exc:
            details = [
                {"field": ".".join(map(str, e["loc"])), "problem": e["msg"]} for e in exc.errors()
            ]
            await self.send("error", {"message": "Invalid message", "details": details})
        except AudioError as exc:
            self.stream, self.last_text = AudioStream(), ""
            await self.send("error", {"message": str(exc)})


@router.websocket("/recommendations/stream")
async def recommendations_stream(socket: WebSocket) -> None:
    global _open
    if not origin_allowed(socket.headers.get("origin")):
        await socket.close(code=1008)
        return
    if _open >= settings.max_websocket_connections:
        await socket.close(code=1013)
        return
    _open += 1
    WEBSOCKETS.inc()
    try:
        await socket.accept()
        session = Session(socket, socket.client.host if socket.client else "unknown")
        while True:
            await session.handle(await socket.receive_text())
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WebSocket failed")
        try:
            await socket.close(code=1011)
        except RuntimeError:
            pass
    finally:
        _open -= 1
        WEBSOCKETS.dec()
