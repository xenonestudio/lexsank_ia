# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Motor de Orquestación Central: coordina estado de nodos local, Colab y cPanel."""

from __future__ import annotations

import asyncio
from typing import Any

from app.clients.colab_client import ColabAPIClient
from app.clients.cpanel_client import CPanelMirrorClient
from app.clients.tts_client import TTSClient
from app.config import Settings
from app.storage.db import SQLiteStore
from app.storage.schemas import DependencyCheck


class Orchestrator:
    """Supervisa los frentes activos y centraliza los checks de alta disponibilidad."""

    def __init__(
        self,
        settings: Settings,
        store: SQLiteStore,
        colab_client: ColabAPIClient,
        tts_client: TTSClient,
        cpanel_client: CPanelMirrorClient,
    ) -> None:
        self._settings = settings
        self._store = store
        self._colab = colab_client
        self._tts = tts_client
        self._cpanel = cpanel_client

    async def check_dependencies(self) -> dict[str, DependencyCheck]:
        """Consulta SQLite y nodos remotos en paralelo con timeouts cortos."""
        db_check: DependencyCheck
        try:
            latency = self._store.ping()
            db_check = DependencyCheck(status="ok", latency_ms=latency, detail="sqlite_wal")
        except Exception as exc:
            db_check = DependencyCheck(status="down", detail=type(exc).__name__)

        colab_check, cpanel_check = await asyncio.gather(
            self._colab.check_health(timeout_s=2.5),
            self._cpanel.check_health(timeout_s=2.5),
        )
        checks: dict[str, DependencyCheck] = {
            "db": db_check,
            "colab": colab_check,
            "cpanel_mirror": cpanel_check,
        }
        if self._settings.TTS_MODE in ("local", "auto"):
            checks["local_tts"] = await self._tts.probe_local()
        return checks

    def topology_summary(self) -> dict[str, Any]:
        """Resumen estructural no sensible de la topología híbrida."""
        return {
            "local_public_base_url": self._settings.LOCAL_PUBLIC_BASE_URL,
            "cpanel_mirror_url": self._settings.CPANEL_MIRROR_URL,
            "cpanel_doc_root": self._settings.CPANEL_DOC_ROOT,
            "tts_mode": self._settings.TTS_MODE,
            "colab_configured": self._colab.is_configured,
            "drive_folder_id": self._settings.GOOGLE_DRIVE_FOLDER_ID,
            "phase": "phase_1_core_voice_hybrid",
        }
