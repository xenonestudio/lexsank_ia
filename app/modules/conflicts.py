# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 8: Gestión de Conflictos, Compartimentación y Escalada."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

Legitimacy = Literal["legitimo", "ambiguo", "manipulacion", "pendiente"]
EscalationLevel = Literal["mediacion", "firmeza", "legal"]
ConflictStatus = Literal["open", "resolved", "escalated"]
SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/conflicts", tags=["M8 - Conflicts & Escalation"])


class ConflictCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    counterparty: str = Field(min_length=2, max_length=120)
    circle_scope: VisibilityScope = "private"
    summary: str = Field(min_length=4, max_length=800)
    legitimacy: Legitimacy = "pendiente"
    escalation_level: EscalationLevel = "mediacion"
    leak_risk_notes: str | None = Field(default=None, max_length=400)
    source_node: SourceNode = "local"


class ConflictUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legitimacy: Legitimacy | None = None
    escalation_level: EscalationLevel | None = None
    status: ConflictStatus | None = None
    leak_risk_notes: str | None = Field(default=None, max_length=400)


@router.post("", response_model=ApiEnvelope[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_conflict(payload: ConflictCreate, request: Request) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    cid = str(uuid.uuid4())
    now = utc_now_iso()
    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO conflicts (
                id, counterparty, circle_scope, summary, legitimacy, escalation_level,
                leak_risk_notes, status, source_node, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?);
            """,
            (
                cid,
                payload.counterparty.strip().replace("\x00", ""),
                payload.circle_scope,
                payload.summary.strip().replace("\x00", ""),
                payload.legitimacy,
                payload.escalation_level,
                payload.leak_risk_notes.strip() if payload.leak_risk_notes else None,
                payload.source_node,
                now,
                now,
            ),
        )
    return ApiEnvelope(
        ok=True,
        data={
            "id": cid,
            "circle_scope": payload.circle_scope,
            "escalation_level": payload.escalation_level,
            "status": "open",
        },
    )


@router.get("", response_model=ApiEnvelope[list[dict[str, Any]]])
def list_conflicts(
    request: Request,
    circle_scope: VisibilityScope = Query(default="private"),
    conflict_status: ConflictStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[dict[str, Any]]]:
    store: SQLiteStore = request.app.state.store
    clauses = ["circle_scope = ?"]
    params: list[Any] = [circle_scope]
    if conflict_status is not None:
        clauses.append("status = ?")
        params.append(conflict_status)
    where_sql = " AND ".join(clauses)
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM conflicts WHERE {where_sql};", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM conflicts WHERE {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
            [*params, limit, offset],
        ).fetchall()
    items = [dict(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )


@router.patch("/{conflict_id}", response_model=ApiEnvelope[dict[str, Any]])
def update_conflict(conflict_id: str, payload: ConflictUpdate, request: Request) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sin campos para actualizar.")
    sets = [f"{k} = ?" for k in updates]
    params: list[Any] = list(updates.values())
    sets.append("updated_at = ?")
    params.extend([utc_now_iso(), conflict_id])
    with store.connection() as conn:
        cur = conn.execute(f"UPDATE conflicts SET {', '.join(sets)} WHERE id = ?;", params)
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflicto no encontrado.")
        row = conn.execute("SELECT * FROM conflicts WHERE id = ?;", (conflict_id,)).fetchone()
    return ApiEnvelope(ok=True, data=dict(row))
