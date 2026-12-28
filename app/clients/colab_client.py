# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Cliente HTTP asíncrono hacia el servidor FastAPI en Google Colab GPU T4."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.storage.schemas import DependencyCheck


class ColabAPIError(RuntimeError):
    """Error controlado al comunicarse con el runtime remoto de Colab."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ColabAPIClient:
    """Wrapper tipado para /health, /tts/clone, /tts/synthesize y /vision/receipt."""

    def __init__(self, base_url: str, api_token: str, timeout_s: float = 60.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_token = api_token
        self._timeout_s = timeout_s

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._base_url.startswith(("http://", "https://")))

    def _auth_headers(self) -> dict[str, str]:
        if not self._api_token:
            raise ColabAPIError("COLAB_TOKEN_MISSING", "Falta COLAB_API_TOKEN en entorno.")
        return {"Authorization": f"Bearer {self._api_token}"}

    async def check_health(self, timeout_s: float = 3.0) -> DependencyCheck:
        """Verifica disponibilidad de Colab sin bloquear el bucle principal."""
        if not self.is_configured:
            return DependencyCheck(status="degraded", detail="COLAB_API_BASE_URL no configurado")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get(f"{self._base_url}/health")
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
            if resp.status_code == 200:
                return DependencyCheck(status="ok", latency_ms=latency, detail="colab_ready")
            return DependencyCheck(
                status="degraded",
                latency_ms=latency,
                detail=f"http_{resp.status_code}",
            )
        except httpx.HTTPError as exc:
            return DependencyCheck(status="down", detail=type(exc).__name__)

    async def clone_voice(
        self,
        ref_audio_bytes: bytes,
        ref_filename: str,
        ref_text: str,
        target_text: str,
        language: str = "es",
    ) -> bytes:
        """Solicita clonación de voz con audio WAV de referencia."""
        if not self.is_configured:
            raise ColabAPIError("COLAB_NOT_CONFIGURED", "COLAB_API_BASE_URL no configurado.")
        if not ref_audio_bytes:
            raise ColabAPIError("AUDIO_EMPTY", "El audio de referencia está vacío.")

        files = {"ref_audio": (ref_filename, ref_audio_bytes, "audio/wav")}
        data = {
            "ref_text": ref_text.strip(),
            "target_text": target_text.strip(),
            "language": language.strip(),
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                resp = await client.post(
                    f"{self._base_url}/tts/clone",
                    headers=self._auth_headers(),
                    files=files,
                    data=data,
                )
        except httpx.HTTPError as exc:
            raise ColabAPIError("COLAB_UNREACHABLE", f"Fallo de red hacia Colab ({type(exc).__name__}).") from exc

        if resp.status_code >= 400:
            raise ColabAPIError(f"COLAB_HTTP_{resp.status_code}", "Error del servidor Colab en /tts/clone.")
        return resp.content

    async def synthesize(self, voice_id: str, text: str, language: str = "es") -> bytes:
        """Síntesis rápida usando un perfil de voz registrado en Colab."""
        if not self.is_configured:
            raise ColabAPIError("COLAB_NOT_CONFIGURED", "COLAB_API_BASE_URL no configurado.")
        payload = {"voice_id": voice_id.strip(), "text": text.strip(), "language": language.strip()}
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                resp = await client.post(
                    f"{self._base_url}/tts/synthesize",
                    headers=self._auth_headers(),
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise ColabAPIError("COLAB_UNREACHABLE", f"Fallo de red hacia Colab ({type(exc).__name__}).") from exc

        if resp.status_code >= 400:
            raise ColabAPIError(f"COLAB_HTTP_{resp.status_code}", "Error del servidor Colab en /tts/synthesize.")
        return resp.content

    async def extract_receipt(self, image_bytes: bytes, filename: str, mime_type: str) -> dict[str, Any]:
        """Envía recibo a Colab para extracción estructurada (Módulo 5)."""
        if not self.is_configured:
            raise ColabAPIError("COLAB_NOT_CONFIGURED", "COLAB_API_BASE_URL no configurado.")
        files = {"image": (filename, image_bytes, mime_type)}
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                resp = await client.post(
                    f"{self._base_url}/vision/receipt",
                    headers=self._auth_headers(),
                    files=files,
                )
        except httpx.HTTPError as exc:
            raise ColabAPIError("COLAB_UNREACHABLE", f"Fallo de red hacia Colab ({type(exc).__name__}).") from exc

        if resp.status_code >= 400:
            raise ColabAPIError(f"COLAB_HTTP_{resp.status_code}", "Error del servidor Colab en /vision/receipt.")
        return dict(resp.json())
