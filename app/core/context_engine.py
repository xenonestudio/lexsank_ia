# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Núcleo de Contexto Unificado (Fase 1 base) con compartimentación por visibility_scope."""

from __future__ import annotations

import json
from typing import Any

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import VisibilityScope


class ContextEngine:
    """Mantiene entradas dinámicas unificadas respaldadas en SQLite."""

    def __init__(self, store: SQLiteStore) -> None:
        self._store = store

    def set_value(
        self,
        key: str,
        value: dict[str, Any],
        visibility_scope: VisibilityScope = "private",
        source_node: str = "local",
    ) -> None:
        """Actualiza un bloque de contexto bajo estrategia last-write-wins UTC."""
        payload = json.dumps(value, ensure_ascii=False)
        with self._store.connection() as conn:
            conn.execute(
                """
                INSERT INTO context_kv (key, value_json, visibility_scope, source_node, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    visibility_scope = excluded.visibility_scope,
                    source_node = excluded.source_node,
                    updated_at = excluded.updated_at;
                """,
                (key.strip(), payload, visibility_scope, source_node, utc_now_iso()),
            )

    def get_value(
        self,
        key: str,
        requested_scope: VisibilityScope = "private",
    ) -> dict[str, Any] | None:
        """Recupera un bloque respetando estrictamente su círculo autorizado."""
        with self._store.connection() as conn:
            row = conn.execute(
                """
                SELECT value_json, visibility_scope
                FROM context_kv
                WHERE key = ?;
                """,
                (key.strip(),),
            ).fetchone()
        if row is None or str(row["visibility_scope"]) != requested_scope:
            return None
        return dict(json.loads(str(row["value_json"])))
