# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Cliente ligero hacia el espejo de contingencia en Producción 1 (ia.lexsank.xyz)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.storage.schemas import DependencyCheck


class CPanelMirrorClient:
    """Gestiona health checks y futuro drenaje de colas contra ia.lexsank.xyz."""

    def __init__(self, base_url: str, api_token: str, timeout_s: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_token = api_token
        self._timeout_s = timeout_s

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._base_url.startswith(("http://", "https://")))

    async def check_health(self, timeout_s: float = 3.0) -> DependencyCheck:
        """Verifica disponibilidad del hosting espejo sin exponer tokens."""
        if not self.is_configured:
            return DependencyCheck(status="degraded", detail="CPANEL_MIRROR_URL no configurado")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.get(f"{self._base_url}/api/v1/health")
            latency = round((time.perf_counter() - t0) * 1000.0, 2)
            if resp.status_code == 200:
                return DependencyCheck(status="ok", latency_ms=latency, detail="cpanel_mirror_ready")
            return DependencyCheck(
                status="degraded",
                latency_ms=latency,
                detail=f"http_{resp.status_code}",
            )
        except httpx.HTTPError as exc:
            return DependencyCheck(status="down", detail=type(exc).__name__)

    async def push_snapshot_meta(self, payload: dict[str, Any]) -> bool:
        """Envía metadatos de estado no sensibles al espejo cPanel cuando esté activo."""
        if not self.is_configured or not self._api_token:
            return False
        headers = {"Authorization": f"Bearer {self._api_token}"}
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                resp = await client.post(
                    f"{self._base_url}/api/v1/sync/heartbeat",
                    headers=headers,
                    json=payload,
                )
            return resp.status_code < 300
        except httpx.HTTPError:
            return False

    async def pull_pending_queue(self, limit: int = 50) -> list[dict[str, Any]]:
        """Obtiene operaciones pendientes encoladas en ia.lexsank.xyz."""
        if not self.is_configured or not self._api_token:
            return []
        safe_limit = max(1, min(limit, 100))
        headers = {"Authorization": f"Bearer {self._api_token}"}
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                resp = await client.get(
                    f"{self._base_url}/api/v1/sync/queue",
                    headers=headers,
                    params={"limit": safe_limit},
                )
            if resp.status_code >= 300:
                return []
            body = resp.json()
            data = body.get("data") or {}
            items = data.get("items") or []
            return list(items) if isinstance(items, list) else []
        except (httpx.HTTPError, ValueError):
            return []

    async def ack_queue_items(self, op_ids: list[str]) -> bool:
        """Confirma drenaje de operaciones ya aplicadas en local."""
        if not self.is_configured or not self._api_token or not op_ids:
            return False
        headers = {"Authorization": f"Bearer {self._api_token}"}
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                resp = await client.post(
                    f"{self._base_url}/api/v1/sync/ack",
                    headers=headers,
                    json={"op_ids": op_ids[:100]},
                )
            return resp.status_code < 300
        except httpx.HTTPError:
            return False
