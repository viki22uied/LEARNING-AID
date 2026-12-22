import asyncio
import io
import math
import os
import threading
from dataclasses import dataclass
from typing import List

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio

from app.config import settings

SAMPLE_RATE = 16_000


class AudioError(ValueError):
    """The audio cannot be used. The message is safe to show to the user."""


@dataclass
class Segment:
    text: str
    start: float
    end: float
    confidence: float


@dataclass
class Transcript:
    text: str
    segments: List[Segment]
    language: str
    duration: float
    confidence: float


class SpeechToText:
    def __init__(self) -> None:
        self.model_name = settings.stt_model
        self.model = None
        self._lock = threading.Lock()

    def load(self) -> None:
        size = self.model_name.removeprefix("whisper-")
        threads = min(8, os.cpu_count() or 4)
        self.model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=threads)

    def decode(self, data: bytes) -> np.ndarray:
        try:
            # Reads the container and resamples, whatever the format or sample rate.
            samples = decode_audio(io.BytesIO(data), sampling_rate=SAMPLE_RATE)
        except Exception as exc:
            raise AudioError("This file could not be read as audio.") from exc
        if len(samples) == 0:
            raise AudioError("This recording is empty.")
        if len(samples) > settings.max_audio_seconds * SAMPLE_RATE:
            limit = settings.max_audio_seconds // 60
            raise AudioError(f"This recording is longer than the {limit} minute limit.")
        return samples

    def transcribe_samples(self, samples: np.ndarray) -> Transcript:
        with self._lock:
            found, info = self.model.transcribe(samples, beam_size=5, vad_filter=True)
            segments = [
                Segment(s.text.strip(), s.start, s.end, round(math.exp(s.avg_logprob), 3))
                for s in found
            ]
        spoken = sum(s.end - s.start for s in segments)
        confidence = (
            sum(s.confidence * (s.end - s.start) for s in segments) / spoken if spoken else 0.0
        )
        return Transcript(
            text=" ".join(s.text for s in segments),
            segments=segments,
            language=info.language,
            duration=round(len(samples) / SAMPLE_RATE, 2),
            confidence=round(confidence, 3),
        )

    async def transcribe(self, data: bytes) -> Transcript:
        return await asyncio.to_thread(lambda: self.transcribe_samples(self.decode(data)))


stt_service = SpeechToText()
