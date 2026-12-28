# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Pruebas aisladas del worker de sincronización bidireccional con ia.lexsank.xyz."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.core.context_engine import ContextEngine
from app.storage.db import SQLiteStore
from app.workers.mirror_sync import MirrorSyncWorker


class _FakeMirrorClient:
    def __init__(self, pending: list[dict[str, Any]]) -> None:
        self.is_configured = True
        self._pending = pending
        self.heartbeats: list[dict[str, Any]] = []
        self.acked: list[str] = []

    async def push_snapshot_meta(self, payload: dict[str, Any]) -> bool:
        self.heartbeats.append(payload)
        return True

    async def pull_pending_queue(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._pending[:limit]

    async def ack_queue_items(self, op_ids: list[str]) -> bool:
        self.acked.extend(op_ids)
        return True


@pytest.mark.asyncio
async def test_mirror_sync_drains_and_acks_operations(tmp_path: Path) -> None:
    store = SQLiteStore(str(tmp_path / "sync.sqlite3"))
    ctx = ContextEngine(store)
    pending = [
        {
            "op_id": "op-ctx-1",
            "entity": "context_kv",
            "operation": "upsert",
            "visibility_scope": "private",
            "source_node": "mobile",
            "payload": {"key": "mood_now", "value": {"mood": "calm"}},
        },
        {
            "op_id": "op-task-1",
            "entity": "tasks_work",
            "operation": "upsert",
            "visibility_scope": "private",
            "source_node": "mobile",
            "payload": {"id": "t-mobile-1", "title": "Revisar batería inversor", "category": "trabajo"},
        },
        {
            "op_id": "op-fin-1",
            "entity": "finance_entries",
            "operation": "upsert",
            "visibility_scope": "private",
            "source_node": "mobile",
            "payload": {
                "id": "f-mobile-1",
                "account_type": "efectivo",
                "account_name": "Billetera",
                "currency": "USD",
                "entry_type": "expense",
                "amount_cents": 1200,
                "description": "Almuerzo ruta",
            },
        },
        {
            "op_id": "op-som-1",
            "entity": "somatic_logs",
            "operation": "upsert",
            "visibility_scope": "private",
            "source_node": "mobile",
            "payload": {
                "id": "s-mobile-1",
                "hydration_level": 6,
                "hunger_level": 4,
                "fatigue_level": 3,
                "mood": "bien",
            },
        },
    ]
    fake = _FakeMirrorClient(pending)
    worker = MirrorSyncWorker(store=store, context_engine=ctx, cpanel_client=fake, interval_s=60)  # type: ignore[arg-type]

    rec = await worker.run_once()
    assert rec.status == "ok"
    assert rec.items_processed == 4
    assert len(fake.heartbeats) == 1
    assert fake.acked == ["op-ctx-1", "op-task-1", "op-fin-1", "op-som-1"]
    assert ctx.get_value("mood_now", "private") == {"mood": "calm"}

    with store.connection() as conn:
        row = conn.execute("SELECT title FROM tasks_work WHERE id = 't-mobile-1';").fetchone()
        fin_row = conn.execute("SELECT description FROM finance_entries WHERE id = 'f-mobile-1';").fetchone()
        som_row = conn.execute("SELECT mood FROM somatic_logs WHERE id = 's-mobile-1';").fetchone()
    assert row is not None and str(row["title"]) == "Revisar batería inversor"
    assert fin_row is not None and str(fin_row["description"]) == "Almuerzo ruta"
    assert som_row is not None and str(som_row["mood"]) == "bien"
