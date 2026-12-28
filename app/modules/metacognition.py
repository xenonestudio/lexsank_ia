# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 11: Perfil Cognitivo, Metacognición y Calibración Semanal."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

EntryType = Literal["reflection", "intuition", "core_value", "negative_space", "weekly_calibration"]
SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/metacognition", tags=["M11 - Metacognition"])


class MetacognitionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entry_type: EntryType
    mood_context: str | None = Field(default=None, max_length=64)
    content: str = Field(min_length=2, max_length=1200)
    week_key: str | None = Field(default=None, pattern=r"^\d{4}-W\d{2}$")
    visibility_scope: VisibilityScope = "private"
    source_node: SourceNode = "local"


def _current_week_key() -> str:
    iso_year, iso_week, _ = datetime.now(timezone.utc).isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


@router.post("", response_model=ApiEnvelope[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_entry(payload: MetacognitionCreate, request: Request) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    eid = str(uuid.uuid4())
    week_key = payload.week_key or _current_week_key()
    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO metacognition_entries (
                id, entry_type, mood_context, content, week_key,
                visibility_scope, source_node, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                eid,
                payload.entry_type,
                payload.mood_context.strip() if payload.mood_context else None,
                payload.content.strip().replace("\x00", ""),
                week_key,
                payload.visibility_scope,
                payload.source_node,
                utc_now_iso(),
            ),
        )
        row = conn.execute("SELECT * FROM metacognition_entries WHERE id = ?;", (eid,)).fetchone()
    return ApiEnvelope(ok=True, data=dict(row))


@router.get("", response_model=ApiEnvelope[list[dict[str, Any]]])
def list_entries(
    request: Request,
    entry_type: EntryType | None = Query(default=None),
    week_key: str | None = Query(default=None, pattern=r"^\d{4}-W\d{2}$"),
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[dict[str, Any]]]:
    store: SQLiteStore = request.app.state.store
    clauses = ["visibility_scope = ?"]
    params: list[Any] = [visibility_scope]
    if entry_type is not None:
        clauses.append("entry_type = ?")
        params.append(entry_type)
    if week_key is not None:
        clauses.append("week_key = ?")
        params.append(week_key)
    where_sql = " AND ".join(clauses)
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(
            conn.execute(f"SELECT COUNT(*) FROM metacognition_entries WHERE {where_sql};", params).fetchone()[0]
        )
        rows = conn.execute(
            f"SELECT * FROM metacognition_entries WHERE {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
            [*params, limit, offset],
        ).fetchall()
    items = [dict(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )


@router.get("/calibration", response_model=ApiEnvelope[dict[str, Any]])
def weekly_calibration_snapshot(
    request: Request,
    week_key: str | None = Query(default=None, pattern=r"^\d{4}-W\d{2}$"),
    visibility_scope: VisibilityScope = Query(default="private"),
) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    target_week = week_key or _current_week_key()
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT entry_type, COUNT(*) AS cnt
            FROM metacognition_entries
            WHERE visibility_scope = ? AND week_key = ?
            GROUP BY entry_type;
            """,
            (visibility_scope, target_week),
        ).fetchall()
    counts = {str(r["entry_type"]): int(r["cnt"]) for r in rows}
    return ApiEnvelope(ok=True, data={"week_key": target_week, "counts_by_type": counts})
