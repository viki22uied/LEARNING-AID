from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.config import settings
from app.core.security import rate_limit
from app.models.schemas import AnalyzeResponse
from app.services.analyze import analyze
from app.services.ml.stt import AudioError

router = APIRouter()


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    dependencies=[Depends(rate_limit("analyze", settings.analyze_rate_limit_per_minute))],
)
async def analyze_audio(audio: UploadFile = File(...)):
    """Transcribe a recording, extract its concepts and recommend matching resources."""
    data = await audio.read(settings.max_file_bytes + 1)
    if len(data) > settings.max_file_bytes:
        raise HTTPException(413, f"The file is larger than {settings.max_file_size_mb} MB")
    try:
        return await analyze(data)
    except AudioError as exc:
        raise HTTPException(422, str(exc)) from exc
