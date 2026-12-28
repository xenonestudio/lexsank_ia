# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Actualizador DDNS periódico para localpc.lexsank.xyz con lock anti-solapamiento y backoff."""

from __future__ import annotations

import asyncio
import random
import time
import uuid
from urllib.parse import urlparse

import httpx

from app.core.security import sanitize_error_code
from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import DdnsStatusPayload, JobRunRecord

JOB_NAME = "ddns_localpc_update"


class DdnsUpdater:
    """Invoca de forma segura CPANEL_DDNS_UPDATE_URL sin filtrar el token en logs ni errores."""

    def __init__(
        self,
        store: SQLiteStore,
        update_url: str,
        public_base_url: str,
        interval_s: int = 300,
        timeout_s: float = 10.0,
    ) -> None:
        self._store = store
        self._update_url = update_url.strip()
        self._hostname = urlparse(public_base_url).hostname or public_base_url
        self._interval_s = interval_s
        self._timeout_s = timeout_s
        self._owner_id = f"ddns-{uuid.uuid4().hex[:8]}"
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._last_run_at: str | None = None
        self._last_status: str = "never"
        self._last_error_code: str | None = None

    @property
    def is_configured(self) -> bool:
        return self._update_url.startswith("https://") and "REEMPLAZAR" not in self._update_url

    def status(self) -> DdnsStatusPayload:
        """Estado público sin exponer la URL secreta del webcall."""
        return DdnsStatusPayload(
            hostname=self._hostname,
            configured=self.is_configured,
            last_run_at=self._last_run_at,
            last_status=self._last_status,  # type: ignore[arg-type]
            last_error_code=self._last_error_code,
            interval_s=self._interval_s,
        )

    async def run_once(self, max_retries: int = 2) -> JobRunRecord:
        """Ejecuta una actualización DDNS protegida por lock TTL y reintentos con jitter."""
        started = utc_now_iso()
        t0 = time.perf_counter()

        if not self.is_configured:
            rec = JobRunRecord(
                job_name=JOB_NAME,
                started_at=started,
                finished_at=utc_now_iso(),
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                status="skipped",
                error_code="DDNS_URL_NOT_CONFIGURED",
            )
            self._last_run_at = rec.finished_at
            self._last_status = "skipped"
            self._last_error_code = rec.error_code
            self._store.record_job_run(rec)
            return rec

        lock_ttl = max(30, min(self._interval_s - 5, 120))
        if not self._store.acquire_job_lock(JOB_NAME, self._owner_id, ttl_s=lock_ttl):
            rec = JobRunRecord(
                job_name=JOB_NAME,
                started_at=started,
                finished_at=utc_now_iso(),
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                status="skipped",
                error_code="LOCK_HELD",
            )
            self._store.record_job_run(rec)
            return rec

        last_err: str | None = None
        ok = False
        try:
            async with httpx.AsyncClient(timeout=self._timeout_s, follow_redirects=True) as client:
                for attempt in range(max_retries + 1):
                    try:
                        resp = await client.get(self._update_url)
                        if 200 <= resp.status_code < 300:
                            ok = True
                            last_err = None
                            break
                        last_err = f"HTTP_{resp.status_code}"
                    except httpx.HTTPError as exc:
                        last_err = sanitize_error_code(type(exc).__name__)
                    if attempt < max_retries:
                        backoff = (2 ** attempt) * 0.5 + random.uniform(0.0, 0.4)
                        await asyncio.sleep(backoff)
        finally:
            self._store.release_job_lock(JOB_NAME, self._owner_id)

        rec = JobRunRecord(
            job_name=JOB_NAME,
            started_at=started,
            finished_at=utc_now_iso(),
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            status="ok" if ok else "error",
            items_processed=1 if ok else 0,
            error_code=last_err,
        )
        self._last_run_at = rec.finished_at
        self._last_status = rec.status
        self._last_error_code = rec.error_code
        self._store.record_job_run(rec)
        return rec

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            await self.run_once()
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=float(self._interval_s))
            except asyncio.TimeoutError:
                continue

    def start(self) -> None:
        """Arranca el bucle periódico en background."""
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop(), name=JOB_NAME)

    async def stop(self) -> None:
        """Detiene el worker limpiamente durante el apagado de la app."""
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
