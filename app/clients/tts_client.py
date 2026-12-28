# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Cliente unificado Qwen3-TTS con política de fallback local / colab / auto."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal

import httpx

from app.clients.colab_client import ColabAPIClient, ColabAPIError
from app.config import TtsMode
from app.storage.schemas import DependencyCheck


@dataclass(frozen=True)
class TtsResult:
    """Resultado de síntesis con trazabilidad del nodo ejecutor."""

    audio_bytes: bytes
    provider: Literal["local", "colab"]
    content_type: str = "audio/wav"


class TTSClient:
    """Enruta peticiones de voz entre el worker local y Colab GPU T4."""

    def __init__(
        self,
        mode: TtsMode,
        local_host: str,
        colab_client: ColabAPIClient,
        local_probe_timeout_s: float = 2.0,
    ) -> None:
        self._mode = mode
        self._local_host = local_host.rstrip("/")
        self._colab = colab_client
        self._local_probe_timeout_s = local_probe_timeout_s

    @property
    def mode(self) -> TtsMode:
        return self._mode

    async def probe_local(self) -> DependencyCheck:
        """Comprueba si el worker local Qwen3-TTS está activo."""
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self._local_probe_timeout_s) as client:
                resp = await client.get(f"{self._local_host}/")
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
            if resp.status_code < 400:
                return DependencyCheck(status="ok", latency_ms=latency, detail="local_tts_up")
            return DependencyCheck(status="degraded", latency_ms=latency, detail=f"http_{resp.status_code}")
        except httpx.HTTPError as exc:
            return DependencyCheck(status="down", detail=type(exc).__name__)

    async def synthesize(self, voice_id: str, text: str, language: str = "es") -> TtsResult:
        """Ejecuta síntesis aplicando estrictamente TTS_MODE."""
        if self._mode == "local":
            audio = await self._synthesize_local(text=text, language=language)
            return TtsResult(audio_bytes=audio, provider="local")

        if self._mode == "colab":
            audio = await self._colab.synthesize(voice_id=voice_id, text=text, language=language)
            return TtsResult(audio_bytes=audio, provider="colab")

        # mode == "auto": prueba worker local rápido y conmuta a Colab si no responde
        local_status = await self.probe_local()
        if local_status.status == "ok":
            try:
                audio = await self._synthesize_local(text=text, language=language)
                return TtsResult(audio_bytes=audio, provider="local")
            except ColabAPIError:
                pass

        audio = await self._colab.synthesize(voice_id=voice_id, text=text, language=language)
        return TtsResult(audio_bytes=audio, provider="colab")

    async def _synthesize_local(self, text: str, language: str) -> bytes:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._local_host}/api/synthesize",
                    json={"text": text.strip(), "language": language.strip()},
                )
        except httpx.HTTPError as exc:
            raise ColabAPIError("LOCAL_TTS_UNREACHABLE", f"Worker local no disponible ({type(exc).__name__}).") from exc

        if resp.status_code >= 400:
            raise ColabAPIError(f"LOCAL_TTS_HTTP_{resp.status_code}", "Fallo en worker local Qwen3-TTS.")
        return resp.content
