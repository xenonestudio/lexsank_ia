# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Worker de sincronización bidireccional local <-> espejo cPanel (ia.lexsank.xyz)."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Any

from app.clients.cpanel_client import CPanelMirrorClient
from app.core.context_engine import ContextEngine
from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import JobRunRecord, VisibilityScope

JOB_NAME = "cpanel_mirror_sync"
_VALID_SCOPES: frozenset[str] = frozenset({"private", "family", "partner", "work", "public_sales"})


class MirrorSyncWorker:
    """Envía heartbeat y drena operaciones encoladas en ia.lexsank.xyz con lock TTL."""

    def __init__(
        self,
        store: SQLiteStore,
        context_engine: ContextEngine,
        cpanel_client: CPanelMirrorClient,
        interval_s: int = 120,
    ) -> None:
        self._store = store
        self._context = context_engine
        self._cpanel = cpanel_client
        self._interval_s = max(30, interval_s)
        self._owner_id = f"sync-{uuid.uuid4().hex[:8]}"
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._last_run_at: str | None = None
        self._last_status: str = "never"
        self._last_drained: int = 0
        self._last_error_code: str | None = None

    def status(self) -> dict[str, Any]:
        return {
            "configured": self._cpanel.is_configured,
            "interval_s": self._interval_s,
            "last_run_at": self._last_run_at,
            "last_status": self._last_status,
            "last_drained_count": self._last_drained,
            "last_error_code": self._last_error_code,
        }

    def _apply_queued_item(self, item: dict[str, Any]) -> bool:
        """Aplica una operación encolada de forma segura (last-write-wins)."""
        entity = str(item.get("entity", "")).strip()
        operation = str(item.get("operation", "upsert")).strip()
        scope_raw = str(item.get("visibility_scope", "private")).strip()
        scope: VisibilityScope = scope_raw if scope_raw in _VALID_SCOPES else "private"  # type: ignore[assignment]
        source_node = str(item.get("source_node", "mobile")).strip()
        payload = item.get("payload")
        if not isinstance(payload, dict):
            return False

        if entity == "context_kv":
            key = str(payload.get("key", "")).strip()
            value = payload.get("value")
            if not key or not isinstance(value, dict):
                return False
            if operation == "upsert":
                self._context.set_value(key=key, value=value, visibility_scope=scope, source_node=source_node)
                return True
            if operation == "delete":
                with self._store.connection() as conn:
                    conn.execute(
                        "DELETE FROM context_kv WHERE key = ? AND visibility_scope = ?;",
                        (key, scope),
                    )
                return True
            return False

        if entity == "tasks_work" and operation == "upsert":
            task_id = str(payload.get("id") or uuid.uuid4())
            title = str(payload.get("title", "")).strip().replace("\x00", "")
            if not title:
                return False
            now = utc_now_iso()
            with self._store.connection() as conn:
                conn.execute(
                    """
                    INSERT INTO tasks_work (
                        id, title, category, event_type, difficulty, duration_min,
                        status, is_incident, visibility_scope, source_node, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        status = excluded.status,
                        updated_at = excluded.updated_at;
                    """,
                    (
                        task_id,
                        title[:160],
                        str(payload.get("category", "trabajo")),
                        str(payload.get("event_type", "cotidiano")),
                        str(payload.get("difficulty", "facil")),
                        max(0, int(payload.get("duration_min", 0))),
                        str(payload.get("status", "pending")),
                        int(bool(payload.get("is_incident", False))),
                        scope,
                        source_node,
                        str(payload.get("created_at", now)),
                        now,
                    ),
                )
            return True

        if entity == "daily_checks" and operation == "upsert":
            cid = str(payload.get("id") or uuid.uuid4())
            with self._store.connection() as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO daily_checks (
                        id, check_type, energy_level, unavailable_min, idle_min,
                        notes, visibility_scope, source_node, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        cid,
                        str(payload.get("check_type", "periodic")),
                        payload.get("energy_level"),
                        max(0, int(payload.get("unavailable_min", 0))),
                        max(0, int(payload.get("idle_min", 0))),
                        str(payload.get("notes", ""))[:1000] or None,
                        scope,
                        source_node,
                        str(payload.get("created_at", utc_now_iso())),
                    ),
                )
            return True

        if entity == "finance_entries" and operation == "upsert":
            eid = str(payload.get("id") or uuid.uuid4())
            desc = str(payload.get("description", "")).strip().replace("\x00", "")
            if not desc:
                return False
            now = utc_now_iso()
            with self._store.connection() as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO finance_entries (
                        id, account_type, account_name, currency, entry_type,
                        amount_cents, tax_iva_cents, status, description, payer,
                        is_unnecessary, visibility_scope, source_node, occurred_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        eid,
                        str(payload.get("account_type", "efectivo")),
                        str(payload.get("account_name", "General"))[:80],
                        str(payload.get("currency", "USD")),
                        str(payload.get("entry_type", "expense")),
                        max(0, int(payload.get("amount_cents", 0))),
                        max(0, int(payload.get("tax_iva_cents", 0))),
                        str(payload.get("status", "disponible")),
                        desc[:240],
                        str(payload.get("payer", ""))[:100] or None,
                        int(bool(payload.get("is_unnecessary", False))),
                        scope,
                        source_node,
                        str(payload.get("occurred_at", now)),
                        now,
                    ),
                )
            return True

        if entity == "somatic_logs" and operation == "upsert":
            sid = str(payload.get("id") or uuid.uuid4())
            with self._store.connection() as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO somatic_logs (
                        id, hydration_level, hunger_level, fatigue_level, pain_level,
                        injury_notes, mood, partner_tension, subtle_signals,
                        visibility_scope, source_node, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        sid,
                        max(1, min(10, int(payload.get("hydration_level", 5)))),
                        max(1, min(10, int(payload.get("hunger_level", 5)))),
                        max(1, min(10, int(payload.get("fatigue_level", 5)))),
                        max(0, min(10, int(payload.get("pain_level", 0)))),
                        str(payload.get("injury_notes", ""))[:300] or None,
                        str(payload.get("mood", "neutral"))[:64],
                        max(0, min(10, int(payload.get("partner_tension", 0)))),
                        str(payload.get("subtle_signals", ""))[:600] or None,
                        scope,
                        source_node,
                        str(payload.get("created_at", utc_now_iso())),
                    ),
                )
            return True

        return False

    async def run_once(self) -> JobRunRecord:
        """Ejecuta un ciclo de heartbeat + drenaje de cola remota."""
        started = utc_now_iso()
        t0 = time.perf_counter()

        if not self._cpanel.is_configured:
            rec = JobRunRecord(
                job_name=JOB_NAME,
                started_at=started,
                finished_at=utc_now_iso(),
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                status="skipped",
                error_code="CPANEL_NOT_CONFIGURED",
            )
            self._last_run_at = rec.finished_at
            self._last_status = "skipped"
            self._last_error_code = rec.error_code
            self._store.record_job_run(rec)
            return rec

        if not self._store.acquire_job_lock(JOB_NAME, self._owner_id, ttl_s=min(self._interval_s, 120)):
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

        drained_ids: list[str] = []
        error_code: str | None = None
        try:
            hb_ok = await self._cpanel.push_snapshot_meta(
                {"node_name": "local", "status": "ok", "synced_at": utc_now_iso()}
            )
            if not hb_ok:
                error_code = "HEARTBEAT_FAILED"

            items = await self._cpanel.pull_pending_queue(limit=50)
            for item in items:
                op_id = str(item.get("op_id", "")).strip()
                if not op_id:
                    continue
                if self._apply_queued_item(item):
                    drained_ids.append(op_id)

            if drained_ids:
                ack_ok = await self._cpanel.ack_queue_items(drained_ids)
                if not ack_ok:
                    error_code = "ACK_FAILED"
        finally:
            self._store.release_job_lock(JOB_NAME, self._owner_id)

        status_val = "ok" if error_code is None else "error"
        rec = JobRunRecord(
            job_name=JOB_NAME,
            started_at=started,
            finished_at=utc_now_iso(),
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            status=status_val,  # type: ignore[arg-type]
            items_processed=len(drained_ids),
            error_code=error_code,
        )
        self._last_run_at = rec.finished_at
        self._last_status = rec.status
        self._last_drained = len(drained_ids)
        self._last_error_code = error_code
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
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop(), name=JOB_NAME)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
