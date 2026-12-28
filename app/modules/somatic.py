# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 10: Motor Somático, Sensorial y Emocional."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/somatic", tags=["M10 - Somatic & Emotional"])


class SomaticCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hydration_level: int = Field(ge=1, le=10)
    hunger_level: int = Field(ge=1, le=10)
    fatigue_level: int = Field(ge=1, le=10)
    pain_level: int = Field(default=0, ge=0, le=10)
    injury_notes: str | None = Field(default=None, max_length=300)
    mood: str = Field(min_length=2, max_length=64)
    partner_tension: int = Field(default=0, ge=0, le=10)
    subtle_signals: str | None = Field(default=None, max_length=600)
    visibility_scope: VisibilityScope = "private"
    source_node: SourceNode = "local"


@router.post("", response_model=ApiEnvelope[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def log_somatic(payload: SomaticCreate, request: Request) -> ApiEnvelope[dict[str, Any]]:
    store: SQLiteStore = request.app.state.store
    sid = str(uuid.uuid4())
    now = utc_now_iso()
    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO somatic_logs (
                id, hydration_level, hunger_level, fatigue_level, pain_level,
                injury_notes, mood, partner_tension, subtle_signals,
                visibility_scope, source_node, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                sid,
                payload.hydration_level,
                payload.hunger_level,
                payload.fatigue_level,
                payload.pain_level,
                payload.injury_notes.strip() if payload.injury_notes else None,
                payload.mood.strip(),
                payload.partner_tension,
                payload.subtle_signals.strip() if payload.subtle_signals else None,
                payload.visibility_scope,
                payload.source_node,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM somatic_logs WHERE id = ?;", (sid,)).fetchone()
    return ApiEnvelope(ok=True, data=dict(row))


@router.get("/latest", response_model=ApiEnvelope[dict[str, Any] | None])
def latest_somatic(
    request: Request,
    visibility_scope: VisibilityScope = Query(default="private"),
) -> ApiEnvelope[dict[str, Any] | None]:
    store: SQLiteStore = request.app.state.store
    with store.connection() as conn:
        row = conn.execute(
            "SELECT * FROM somatic_logs WHERE visibility_scope = ? ORDER BY created_at DESC LIMIT 1;",
            (visibility_scope,),
        ).fetchone()
    return ApiEnvelope(ok=True, data=dict(row) if row else None)


@router.get("", response_model=ApiEnvelope[list[dict[str, Any]]])
def list_somatic(
    request: Request,
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[dict[str, Any]]]:
    store: SQLiteStore = request.app.state.store
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(
            conn.execute("SELECT COUNT(*) FROM somatic_logs WHERE visibility_scope = ?;", (visibility_scope,)).fetchone()[0]
        )
        rows = conn.execute(
            "SELECT * FROM somatic_logs WHERE visibility_scope = ? ORDER BY created_at DESC LIMIT ? OFFSET ?;",
            (visibility_scope, limit, offset),
        ).fetchall()
    items = [dict(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )
