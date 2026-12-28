# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Punto de entrada FastAPI de Proyecto Lexai Ultimate (Fase 1)."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.clients.colab_client import ColabAPIClient
from app.clients.cpanel_client import CPanelMirrorClient
from app.clients.drive_client import DriveClient
from app.clients.tts_client import TTSClient
from app.config import Settings, get_settings
from app.core.context_engine import ContextEngine
from app.core.orchestrator import Orchestrator
from app.core.security import (
    SECURITY_HEADERS,
    require_admin_telemetry_token,
    require_mobile_or_admin_token,
)
from app.modules.conflicts import router as conflicts_router
from app.modules.daily_check import router as daily_check_router
from app.modules.debts_favors import router as debts_favors_router
from app.modules.decisions import router as decisions_router
from app.modules.finance import router as finance_router
from app.modules.media_ai import router as media_ai_router
from app.modules.metacognition import router as metacognition_router
from app.modules.mobility import router as mobility_router
from app.modules.social_graph import router as social_graph_router
from app.modules.somatic import router as somatic_router
from app.modules.tasks_work import router as tasks_work_router
from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import (
    ApiEnvelope,
    DdnsStatusPayload,
    HealthPublicPayload,
    HealthStatus,
    JobRunRecord,
    TelemetryPayload,
)
from app.workers.ddns_updater import DdnsUpdater
from app.workers.mirror_sync import MirrorSyncWorker


def create_app(
    settings_override: Settings | None = None,
    start_background_workers: bool = True,
) -> FastAPI:
    """Factory tipada para producción y pruebas aisladas."""
    settings = settings_override or get_settings()
    started_at = time.monotonic()

    store = SQLiteStore(settings.LEXAI_DB_PATH)
    context_engine = ContextEngine(store)
    colab_client = ColabAPIClient(
        base_url=settings.COLAB_API_BASE_URL,
        api_token=settings.COLAB_API_TOKEN,
        timeout_s=settings.COLAB_REQUEST_TIMEOUT_S,
    )
    tts_client = TTSClient(
        mode=settings.TTS_MODE,
        local_host=settings.LOCAL_TTS_HOST,
        colab_client=colab_client,
        local_probe_timeout_s=settings.TTS_LOCAL_PROBE_TIMEOUT_S,
    )
    cpanel_client = CPanelMirrorClient(
        base_url=settings.CPANEL_MIRROR_URL,
        api_token=settings.CPANEL_API_TOKEN,
        timeout_s=settings.CPANEL_REQUEST_TIMEOUT_S,
    )
    drive_client = DriveClient(
        folder_id=settings.GOOGLE_DRIVE_FOLDER_ID,
        credentials_path=settings.GOOGLE_APPLICATION_CREDENTIALS,
    )
    orchestrator = Orchestrator(
        settings=settings,
        store=store,
        colab_client=colab_client,
        tts_client=tts_client,
        cpanel_client=cpanel_client,
    )
    ddns_updater = DdnsUpdater(
        store=store,
        update_url=settings.CPANEL_DDNS_UPDATE_URL,
        public_base_url=settings.LOCAL_PUBLIC_BASE_URL,
        interval_s=settings.DDNS_UPDATE_INTERVAL_S,
        timeout_s=settings.DDNS_REQUEST_TIMEOUT_S,
    )
    mirror_sync = MirrorSyncWorker(
        store=store,
        context_engine=context_engine,
        cpanel_client=cpanel_client,
        interval_s=120,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if start_background_workers and settings.LEXAI_ENV != "test":
            ddns_updater.start()
            mirror_sync.start()
        try:
            yield
        finally:
            await mirror_sync.stop()
            await ddns_updater.stop()

    app = FastAPI(
        title="Lexai Ultimate API",
        version=settings.LEXAI_VERSION,
        docs_url="/docs" if settings.LEXAI_ENV != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.store = store
    app.state.context_engine = context_engine
    app.state.orchestrator = orchestrator
    app.state.colab_client = colab_client
    app.state.drive_client = drive_client
    app.state.tts_client = tts_client
    app.state.ddns_updater = ddns_updater
    app.state.mirror_sync = mirror_sync

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    @app.middleware("http")
    async def headers_and_metrics(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        t0 = time.perf_counter()
        response = await call_next(request)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        for header, val in SECURITY_HEADERS.items():
            response.headers.setdefault(header, val)
        if request.url.path.startswith("/api/v1/telemetry"):
            response.headers["Cache-Control"] = "no-store, private"
        if request.url.path != "/api/v1/health":
            store.record_request_metric(request.url.path, response.status_code, latency_ms)
        return response

    @app.get("/api/v1/health", response_model=ApiEnvelope[HealthPublicPayload])
    async def health() -> ApiEnvelope[HealthPublicPayload]:
        checks = await orchestrator.check_dependencies()
        overall: HealthStatus = "ok"
        if checks["db"].status == "down":
            overall = "down"
        elif any(c.status != "ok" for c in checks.values()):
            overall = "degraded"
        payload = HealthPublicPayload(
            ok=overall != "down",
            status=overall,
            version=settings.LEXAI_VERSION,
            environment=settings.LEXAI_ENV,
            uptime_sec=round(time.monotonic() - started_at, 2),
            timestamp=utc_now_iso(),
            checks=checks,
        )
        return ApiEnvelope(ok=payload.ok, data=payload)

    @app.get("/api/v1/ddns/status", response_model=ApiEnvelope[DdnsStatusPayload])
    async def ddns_status() -> ApiEnvelope[DdnsStatusPayload]:
        return ApiEnvelope(ok=True, data=ddns_updater.status())

    @app.get("/api/v1/orchestrate/status", response_model=ApiEnvelope[dict[str, Any]])
    async def orchestrate_status() -> ApiEnvelope[dict[str, Any]]:
        return ApiEnvelope(ok=True, data=orchestrator.topology_summary())

    @app.get("/api/v1/sync/status", response_model=ApiEnvelope[dict[str, Any]])
    async def sync_status() -> ApiEnvelope[dict[str, Any]]:
        return ApiEnvelope(ok=True, data=mirror_sync.status())

    @app.post(
        "/api/v1/sync/run",
        response_model=ApiEnvelope[JobRunRecord],
        dependencies=[Depends(require_admin_telemetry_token)],
    )
    async def sync_run_now() -> ApiEnvelope[JobRunRecord]:
        rec = await mirror_sync.run_once()
        return ApiEnvelope(ok=rec.status != "error", data=rec)

    @app.get(
        "/api/v1/telemetry",
        response_model=ApiEnvelope[TelemetryPayload],
        dependencies=[Depends(require_admin_telemetry_token)],
    )
    async def telemetry() -> ApiEnvelope[TelemetryPayload]:
        summary = store.get_request_summary()
        payload = TelemetryPayload(
            uptime_sec=round(time.monotonic() - started_at, 2),
            requests_total=summary["requests_total"],
            errors_4xx=summary["errors_4xx"],
            errors_5xx=summary["errors_5xx"],
            latency_avg_ms=summary["latency_avg_ms"],
            top_routes=summary["top_routes"],
            recent_jobs=store.get_recent_jobs(limit=20),
            nodes=orchestrator.topology_summary(),
        )
        return ApiEnvelope(ok=True, data=payload)

    @app.post(
        "/api/v1/backup/drive",
        response_model=ApiEnvelope[dict[str, Any]],
        dependencies=[Depends(require_admin_telemetry_token)],
    )
    async def backup_drive_snapshot() -> ApiEnvelope[dict[str, Any]]:
        result = drive_client.write_local_backup(store)
        return ApiEnvelope(ok=True, data=result)

    _mobile_or_admin = [Depends(require_mobile_or_admin_token)]
    _admin_only = [Depends(require_admin_telemetry_token)]

    for module_router in (tasks_work_router, daily_check_router, finance_router, somatic_router):
        app.include_router(module_router, dependencies=_mobile_or_admin)

    for module_router in (
        debts_favors_router,
        mobility_router,
        decisions_router,
        social_graph_router,
        conflicts_router,
        metacognition_router,
        media_ai_router,
    ):
        app.include_router(module_router, dependencies=_admin_only)

    return app


app = create_app()
