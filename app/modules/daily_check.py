# LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
# Creado: 2026-12-28 | Editado: 2026-12-28
"""Módulo 3: Protocolo de Chequeo Diario, Indisponibilidad y Tiempos Muertos."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Header, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.storage.db import SQLiteStore, utc_now_iso
from app.storage.schemas import ApiEnvelope, PageMeta, VisibilityScope

CheckType = Literal["morning", "periodic", "unavailability", "idle_window"]
SourceNode = Literal["local", "colab", "cpanel", "mobile"]

router = APIRouter(prefix="/api/v1/daily-checks", tags=["M3 - Daily Check"])


class DailyCheckCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_type: CheckType
    energy_level: int | None = Field(default=None, ge=1, le=10)
    unavailable_min: int = Field(default=0, ge=0, le=1440)
    idle_min: int = Field(default=0, ge=0, le=1440)
    notes: str | None = Field(default=None, max_length=1000)
    suggested_action: str | None = Field(default=None, max_length=300)
    visibility_scope: VisibilityScope = "private"
    source_node: SourceNode = "local"


class DailyCheckOut(BaseModel):
    id: str
    check_type: CheckType
    energy_level: int | None
    unavailable_min: int
    idle_min: int
    notes: str | None
    suggested_action: str | None
    visibility_scope: VisibilityScope
    source_node: SourceNode
    created_at: str


class DailySummaryOut(BaseModel):
    date_utc: str
    checks_count: int
    unavailable_min_total: int
    idle_min_total: int
    avg_energy_level: float | None


def _row_to_check(row: Any) -> DailyCheckOut:
    return DailyCheckOut(
        id=str(row["id"]),
        check_type=row["check_type"],
        energy_level=int(row["energy_level"]) if row["energy_level"] is not None else None,
        unavailable_min=int(row["unavailable_min"]),
        idle_min=int(row["idle_min"]),
        notes=str(row["notes"]) if row["notes"] is not None else None,
        suggested_action=str(row["suggested_action"]) if row["suggested_action"] is not None else None,
        visibility_scope=row["visibility_scope"],
        source_node=row["source_node"],
        created_at=str(row["created_at"]),
    )


@router.post("", response_model=ApiEnvelope[DailyCheckOut], status_code=status.HTTP_201_CREATED)
def create_daily_check(
    payload: DailyCheckCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ApiEnvelope[DailyCheckOut]:
    store: SQLiteStore = request.app.state.store
    if idempotency_key:
        cached = store.get_idempotency(idempotency_key.strip(), "m3_create_check")
        if cached is not None:
            return ApiEnvelope(ok=True, data=DailyCheckOut.model_validate_json(cached))

    check_id = str(uuid.uuid4())
    now = utc_now_iso()
    notes = payload.notes.strip().replace("\x00", "") if payload.notes else None
    action = payload.suggested_action.strip().replace("\x00", "") if payload.suggested_action else None

    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO daily_checks (
                id, check_type, energy_level, unavailable_min, idle_min,
                notes, suggested_action, visibility_scope, source_node, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                check_id,
                payload.check_type,
                payload.energy_level,
                payload.unavailable_min,
                payload.idle_min,
                notes,
                action,
                payload.visibility_scope,
                payload.source_node,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM daily_checks WHERE id = ?;", (check_id,)).fetchone()

    out = _row_to_check(row)
    if idempotency_key:
        store.save_idempotency(idempotency_key.strip(), "m3_create_check", out.model_dump_json())
    return ApiEnvelope(ok=True, data=out)


@router.get("", response_model=ApiEnvelope[list[DailyCheckOut]])
def list_daily_checks(
    request: Request,
    check_type: CheckType | None = Query(default=None),
    visibility_scope: VisibilityScope = Query(default="private"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ApiEnvelope[list[DailyCheckOut]]:
    store: SQLiteStore = request.app.state.store
    clauses = ["visibility_scope = ?"]
    params: list[Any] = [visibility_scope]
    if check_type is not None:
        clauses.append("check_type = ?")
        params.append(check_type)

    where_sql = " AND ".join(clauses)
    offset = (page - 1) * limit
    with store.connection() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM daily_checks WHERE {where_sql};", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM daily_checks WHERE {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
            [*params, limit, offset],
        ).fetchall()

    items = [_row_to_check(r) for r in rows]
    return ApiEnvelope(
        ok=True,
        data=items,
        meta=PageMeta(page=page, limit=limit, total=total, hasMore=(offset + len(items)) < total),
    )


@router.get("/summary", response_model=ApiEnvelope[DailySummaryOut])
def daily_summary(
    request: Request,
    date_utc: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    visibility_scope: VisibilityScope = Query(default="private"),
) -> ApiEnvelope[DailySummaryOut]:
    store: SQLiteStore = request.app.state.store
    target_date = date_utc or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS cnt,
                COALESCE(SUM(unavailable_min), 0) AS unavail,
                COALESCE(SUM(idle_min), 0) AS idle,
                AVG(energy_level) AS avg_energy
            FROM daily_checks
            WHERE visibility_scope = ? AND substr(created_at, 1, 10) = ?;
            """,
            (visibility_scope, target_date),
        ).fetchone()

    avg_e = round(float(row["avg_energy"]), 2) if row["avg_energy"] is not None else None
    return ApiEnvelope(
        ok=True,
        data=DailySummaryOut(
            date_utc=target_date,
            checks_count=int(row["cnt"] or 0),
            unavailable_min_total=int(row["unavail"] or 0),
            idle_min_total=int(row["idle"] or 0),
            avg_energy_level=avg_e,
        ),
    )
