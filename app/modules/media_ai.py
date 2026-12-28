# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Rutas FastAPI para síntesis de voz (Qwen3-TTS) y visión de recibos (Colab T4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from app.clients.colab_client import ColabAPIClient, ColabAPIError
from app.clients.tts_client import TTSClient
from app.storage.schemas import ApiEnvelope

MAX_RECEIPT_BYTES = 10 * 1024 * 1024
_ALLOWED_IMAGE_TYPES: frozenset[str] = frozenset({"image/jpeg", "image/png", "image/webp"})

router = APIRouter(prefix="/api/v1", tags=["IA - TTS & Vision"])


class SynthesizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice_id: str = Field(min_length=1, max_length=48)
    text: str = Field(min_length=1, max_length=1200)
    language: str = Field(default="es", min_length=2, max_length=16)


@router.post("/tts/synthesize")
async def tts_synthesize(payload: SynthesizeRequest, request: Request) -> Response:
    """Enruta síntesis de voz mediante TTSClient (auto | local | colab)."""
    tts_client: TTSClient = request.app.state.tts_client
    try:
        result = await tts_client.synthesize(
            voice_id=payload.voice_id,
            text=payload.text,
            language=payload.language,
        )
    except ColabAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=exc.message) from exc
    return Response(
        content=result.audio_bytes,
        media_type=result.content_type,
        headers={"X-Lexai-TTS-Provider": result.provider},
    )


@router.post("/vision/receipt", response_model=ApiEnvelope[dict[str, Any]])
async def vision_receipt(request: Request, image: UploadFile = File(...)) -> ApiEnvelope[dict[str, Any]]:
    """Envía un recibo (JPEG/PNG/WebP <= 10 MB) a Colab para extracción M5."""
    mime = (image.content_type or "").lower().strip()
    if mime not in _ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Formato de imagen no soportado.")
    raw = await image.read()
    if not raw or len(raw) > MAX_RECEIPT_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tamaño de imagen inválido (máx 10 MB).")

    colab_client: ColabAPIClient = request.app.state.colab_client
    try:
        extracted = await colab_client.extract_receipt(
            image_bytes=raw,
            filename=image.filename or "receipt.jpg",
            mime_type=mime,
        )
    except ColabAPIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=exc.message) from exc
    return ApiEnvelope(ok=True, data=extracted)
